"""Una cola privada por empresa, con checkpoints de LangGraph y un registro separado de envíos."""

import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TypedDict
from urllib.error import URLError
from urllib.parse import urlsplit

from catalogo import run as catalogue
from operador import (
    ROOT,
    Operator,
    evidence_rows,
    load,
    local_context,
    now,
    save,
    text,
    web,
)

CONFIG = {"configurable": {"thread_id": "empresa"}, "recursion_limit": 40}
SETTINGS = Path("empresa.json")
FLOW_DB = "flujo.sqlite3"
FINAL = {"descartado", "aprobado", "rechazado", "cerrado"}
CASE_KEY = re.compile(r"[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*\Z")


class State(TypedDict, total=False):
    public: dict
    profile: dict
    discovery: dict
    refreshed_at: str
    catalogue_message: str
    context_hash: str
    cases: dict
    selected: str
    brief: dict
    decision: dict
    event: dict
    seen: list
    remaining: int


def ledger(action, key, *args):
    run = subprocess.run(
        [sys.executable, ROOT / "scripts/envio.py", action, key, *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if run.returncode:
        raise ValueError(run.stderr.strip() or "El registro bloqueó la acción.")
    return run.stdout.strip()


def tomorrow():
    return (datetime.now(UTC) + timedelta(days=1)).isoformat()


def future(value):
    try:
        date = datetime.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return tomorrow()
    if date is None or date.utcoffset() is None or date <= datetime.now(UTC):
        return tomorrow()
    return date.astimezone(UTC).isoformat()


def history_case(key):
    path = Path("casos") / (hashlib.sha256(key.encode()).hexdigest() + ".json")
    return path, load(path) if path.exists() else {"key": key, "log": []}


def collect_tips(route):
    file = ROOT / "references/program-evidence.json"
    if not file.is_file():
        return []
    records = load(file)
    if isinstance(records, dict):
        records = records.get("records", [])
    ids = set(route["ids"])
    aliases = {
        "programa-fund-for-innovation-in-development": "FID",
        "programa-intercom-para-startups-referidas-por-tfd": "Intercom Early Stage",
        "cohorte-notion": "Notion for Startups",
    }
    labels = {aliases.get(i) for i in ids}
    name = (route["name"] + " " + " ".join(ids)).casefold()
    return [
        row
        for row in records
        if isinstance(row, dict)
        and (
            row.get("program") in labels
            or set(row.get("routeIds") or []) & ids
            or (row.get("program") and str(row["program"]).casefold() in name)
        )
    ]


def verify_owner(site, initialize=False):
    """Un checkpoint restaurado debe seguir unido a su propio dominio."""
    path = Path(FLOW_DB)
    stored = None
    exists = path.is_file()
    if exists:
        with sqlite3.connect(path) as db:
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "empresa_propietaria" in names:
                stored = db.execute("SELECT sitio FROM empresa_propietaria WHERE id=1").fetchone()
            if not stored and names:
                raise ValueError(
                    "Este checkpoint carece de un dominio verificable. Recupera el expediente original."
                )
    if stored:
        if stored[0] != site:
            raise ValueError("El dominio no coincide con la empresa propietaria del checkpoint.")
        return
    if not SETTINGS.exists() and (Path("perfil.json").exists() or Path("casos").is_dir() or exists):
        raise ValueError(
            "Restauración incompleta. Recupera empresa.json y su checkpoint original antes de continuar."
        )
    if initialize:
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS empresa_propietaria (id INTEGER PRIMARY KEY, sitio TEXT NOT NULL)"
            )
            db.execute("INSERT INTO empresa_propietaria VALUES (1,?)", (site,))


def context_settings():
    if SETTINGS.is_file():
        return load(SETTINGS)
    # Los expedientes anteriores siguen funcionando sin exponer el mandato a la búsqueda pública.
    raise ValueError(
        "Expediente anterior sin dominio. Ejecuta flujo.py iniciar --empresa https://TU-DOMINIO."
    )


def public_sources(info):
    facts = evidence_rows(info["facts"])
    for fact in facts:
        web(fact["source"])
    return info


def first_party(url, source_urls):
    host = urlsplit(web(url)).hostname.casefold()
    for source in source_urls:
        root = urlsplit(web(source)).hostname.casefold().removeprefix("www.")
        if host == root or host.endswith("." + root):
            return True
    return False


def check_attachments(package, folder):
    for attachment in package.get("anexos", []):
        if not folder or not isinstance(attachment, dict):
            raise ValueError("Vincula el anexo autorizado con su archivo y SHA-256 antes de enviar.")
        base = Path(folder).resolve(strict=True)
        path = (base / attachment["archivo"]).resolve(strict=True)
        if not path.is_relative_to(base) or not path.is_file():
            raise ValueError("El anexo está fuera de la carpeta que eligió el founder.")
        checksum = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(65536), b""):
                checksum.update(chunk)
        if checksum.hexdigest() != attachment["sha256"]:
            raise ValueError("Cambió el anexo desde la preparación del paquete.")


def qualify(decision):
    assessment = decision["worth"]
    eligible = assessment["eligibility"]
    if eligible not in {"cumple", "no_cumple", "sin_evidencia"}:
        raise ValueError("El veredicto requiere elegibilidad comprobada o una laguna explícita.")
    for name in ("alternative", "evidence", "unit"):
        text(assessment[name])
    if decision["status"] != "avanzar":
        return
    if eligible != "cumple":
        decision.update(
            status="descartar" if eligible == "no_cumple" else "aplazar",
            next="Revisar la evidencia de elegibilidad.",
            package=None,
        )
        return
    if assessment["kind"] == "credito":
        values = [assessment.get(k) for k in ("usable", "cost")]
        if any(type(v) not in (float, int) or not math.isfinite(v) or v < 0 for v in values):
            decision.update(
                status="aplazar", next="Confirmar consumo y costes en la misma moneda.", package=None
            )
        elif values[0] <= values[1]:
            decision.update(
                status="descartar",
                next="El coste adicional cubre o supera el ahorro verificable.",
                package=None,
            )
    elif assessment["kind"] not in {"inversion", "piloto", "grant", "otro"}:
        raise ValueError("Se requiere un tipo de beneficio para evaluar su utilidad.")


def graph(saver, operator, settings, catalogue_file=None):
    from langgraph.graph import END, START, StateGraph

    def public(state):
        last = state.get("refreshed_at")
        if last and datetime.now(UTC) - datetime.fromisoformat(last) < timedelta(days=30):
            return {}
        result = operator.ask(
            "empresa pública",
            "Investiga esta compañía comenzando por el dominio. Lee producto, precios, documentación, "
            "redes vinculadas, Maps si la ubicación importa y experiencias públicas pertinentes. Distingue "
            "homónimos. Devuelve {facts:[{fact,source:URL,date,certainty}],gaps:[texto]}. "
            "Una fuente inaccesible deja un vacío. Omite datos personales ajenos al negocio.",
            {"site": settings["site"]},
            online=True,
        )
        return {"public": public_sources(result), "refreshed_at": now()}

    def profile(state):
        material = local_context(settings.get("folder"))
        corrections = Path("correcciones.md")
        data = {
            "refreshed": state["refreshed_at"],
            "folder": material,
            "corrections": corrections.read_text() if corrections.is_file() else "",
            "mandate": Path("mandato.md").read_text(),
        }
        fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        if state.get("profile") and state.get("context_hash") == fingerprint:
            return {}
        result = operator.ask(
            "perfil privado",
            "Sobre la ficha pública incorpora solo los materiales privados autorizados y contexto previo. "
            "Devuelve {facts:[{fact,source,date,certainty}],gaps:[texto],conflicts:[texto]}. "
            "Distingue origen, divulgación y contradicciones. No inventes financiación ni gasto; "
            "marca los archivos pendientes de extracción. Este paso no usa búsqueda web.",
            {"public": state["public"], "local": data, "previous": state.get("profile", {})},
        )
        evidence_rows(result["facts"])
        Path("casos").mkdir(exist_ok=True)
        save("perfil.json", {"public": state["public"], "combined": result, "pending": material["pending"]})
        return {"profile": result, "context_hash": fingerprint}

    def refresh(state):
        try:
            result = catalogue("actualizar", catalogue_file)
            message = f"{result['presentes']} vías, consultadas {result['consulta']}"
            cases = dict(state.get("cases", {}))
            changed = {i for i, change in result["cambios"].items() if change != "nueva"}
            for key, case in cases.items():
                if changed.intersection(case["ids"]) and case["status"] not in {
                    "aprobado",
                    "rechazado",
                    "cerrado",
                }:
                    cases[key] = {**case, "status": "revisar", "due": ""}
        except (ValueError, OSError, URLError, sqlite3.Error) as error:
            message = f"Catálogo sin actualizar: {error}"
            cases = state.get("cases", {})
        discoveries = state.get("discovery", {})
        stamp = discoveries.get("at")
        if not stamp or datetime.now(UTC) - datetime.fromisoformat(stamp) >= timedelta(days=7):
            found = operator.ask(
                "nuevas convocatorias",
                "Busca hasta tres programas vigentes adicionales al catálogo con sitio oficial "
                "y afinidad con la actividad pública de la startup. Devuelve {routes:[{program,route,"
                "sourceUrl,benefit,context}]}; sin evidencia fresca devuelve routes vacía. "
                "No uses datos privados, enlaces de canje ni rutas de referido privadas.",
                {"facts": state["public"]["facts"], "catalogue": available_names()},
                online=True,
            )
            extras = dict(discoveries.get("routes", {}))
            for row in found["routes"][:3]:
                route = {
                    field: text(row[field])
                    for field in ("program", "route", "sourceUrl", "benefit", "context")
                }
                route["sourceUrl"] = web(route["sourceUrl"])
                rid = "hallazgo-" + hashlib.sha256(route["sourceUrl"].encode()).hexdigest()[:20]
                extras[rid] = {**route, "id": rid}
            discoveries = {"at": now(), "routes": extras}
        return {"catalogue_message": message, "cases": cases, "discovery": discoveries}

    def select(state):
        cases = dict(state.get("cases", {}))
        seen = set(state["seen"])
        current = now()
        available = [
            key
            for key, item in cases.items()
            if key not in seen and item["status"] not in FINAL and item.get("due", "") <= current
        ]
        # Revisiones por fecha, luego el valor ya evaluado por esa empresa.
        if available:
            key = min(
                available, key=lambda k: (cases[k]["status"] == "cola", cases[k]["due"], cases[k]["rank"], k)
            )
            return {"selected": key}
        try:
            rows = [r["datos"] for r in catalogue("ver")["oportunidades"] if r["presente"]]
        except ValueError:
            rows = []
        rows.extend(state.get("discovery", {}).get("routes", {}).values())
        known = {i: k for k, entry in cases.items() for i in entry["ids"]}
        new = [r for r in rows if r["id"] not in known]
        result = (
            operator.ask(
                "prioridad",
                "Escoge hasta tres vías que merecen una revisión por gasto sustituible, costes, horas, "
                "elegibilidad y plazo. Un cupo nominal grande no tiene prioridad automática. Usa la mejor "
                "alternativa y evita duplicar gasto. Si no queda una vía útil, devuelve una lista vacía. "
                "Une referidos y accesos excluyentes bajo la misma clave empresa/proveedor/edicion, incluidos "
                "aliases de casos históricos. Reutiliza cualquier clave equivalente del expediente. Devuelve "
                "{candidates:[{key,name,ids:[id],reason}]}, en orden de utilidad. Cada ID debe venir de rows. "
                "Las posiciones no expresan una probabilidad de recibir fondos.",
                {
                    "profile": state["profile"],
                    "rows": new,
                    "cases": cases,
                    "previous_submissions": prior_keys(),
                },
            )
            if new
            else {"candidates": []}
        )
        by_id = {r["id"]: r for r in new}
        for rank, pick in enumerate(result["candidates"][:3]):
            key, ids = text(pick["key"]), pick["ids"]
            if (
                not CASE_KEY.fullmatch(key)
                or not isinstance(ids, list)
                or not ids
                or any(i not in by_id for i in ids)
                or len(set(ids)) != len(ids)
            ):
                raise ValueError("La propuesta no identifica la empresa, programa, edición y vías públicas.")
            if any(i in known and known[i] != key for i in ids):
                raise ValueError("Una vía ya tiene un expediente canónico distinto.")
            known.update({i: key for i in ids})
            if key in cases:
                cases[key] = {**cases[key], "ids": sorted(set(cases[key]["ids"]) | set(ids))}
            else:
                cases[key] = {
                    "name": text(pick["name"]),
                    "ids": ids,
                    "status": "cola",
                    "due": "",
                    "rank": rank,
                    "reason": text(pick["reason"]),
                }
        all_ready = [k for k, v in cases.items() if v["status"] == "cola" and k not in seen]
        return {"cases": cases, "selected": min(all_ready, key=lambda k: (cases[k]["rank"], k), default="")}

    def investigate(state):
        key = state["selected"]
        case = state["cases"][key]
        previous_state = ledger("ver", key)
        if previous_state in {"incierto", "confirmado"}:
            return {"brief": {"ledger": previous_state}}
        sources = []
        for route_id in case["ids"]:
            extra = state.get("discovery", {}).get("routes", {}).get(route_id)
            if extra:
                sources.append(extra)
                continue
            route = catalogue("ver", key=route_id)["historial"][-1]
            sources.append({"status": route["tipo"], **route["datos"]})
        brief = operator.ask(
            "convocatoria pública",
            "Consulta el enlace oficial, bases, formulario y FAQ actuales. Busca experiencias de "
            "comunidad fechadas de esa edición o país, y contrástalas con la fuente oficial. "
            "Los tips de research son pistas por revalidar. Devuelve {official:[{fact,source,date,certainty}],"
            "community:[{fact,source,date,certainty}],fields:[texto],gaps:[texto]}. Distingue un paso "
            "detrás de login de una pregunta vista. Un testimonio jamás sustituye un requisito oficial.",
            {"program": case["name"], "routes": sources, "tips": collect_tips(case)},
            online=True,
        )
        for group in ("official", "community"):
            for fact in evidence_rows(brief[group]):
                web(fact["source"])
        origins = [row["sourceUrl"] for row in sources]
        # El catálogo identifica por separado la fuente comprobada del consejo y el testimonio UGC.
        origins.extend(row["advice"]["sourceUrl"] for row in sources if row.get("advice"))
        origins.extend(
            tip["source"] for tip in collect_tips(case) if tip.get("kind") in {"official", "official_support"}
        )
        # Una pauta de comunidad o el formulario de un tercero necesita corroboración del proveedor.
        corroborated = [r for r in brief["official"] if first_party(r["source"], origins)]
        brief["external_to_verify"] = [r for r in brief["official"] if r not in corroborated]
        brief["official"] = corroborated
        if not corroborated:
            brief["blocked"] = "Falta evidencia de condiciones en el dominio oficial del programa."
        return {"brief": brief}

    def decide(state):
        key = state["selected"]
        if state["brief"].get("blocked"):
            return {"decision": {"status": "bloqueado", "reason": state["brief"]["blocked"]}}
        if state["brief"].get("ledger"):
            return {"decision": {"status": "conciliar"}}
        _, history = history_case(key)
        cases = state["cases"]
        lessons = [item["lesson"] for item in cases.values() if item.get("lesson")]
        result = operator.ask(
            "valor y solicitud",
            "Verifica elegibilidad y valor neto frente al gasto sustituible antes del vencimiento, "
            "costes obligatorios, horas y alternativas. Para pilotos o inversión trata riesgos y derechos. "
            "Decide avanzar, aplazar o descartar. Justifica la incertidumbre y los criterios desconocidos. "
            "Usa únicamente hechos divulgables al destinatario y consejos vigentes. "
            "Prepara campos concretos y documentos de la convocatoria, pregunta solo por lo que falta. "
            "Devuelve {status:'avanzar|aplazar|descartar',reason,remaining:[texto],next,due:ISOconZona, "
            "worth:{eligibility:'cumple|no_cumple|sin_evidencia',kind:'credito|grant|piloto|inversion|otro',"
            "usable:importe de gasto sustituible antes de vencer o null,cost:coste obligatorio incremental o null,"
            "unit:moneda o unidad,alternative,evidence,effort_hours:número o null}, "
            "learning:{observation,scope,evidence,next_trial},package:null o {clave,cuenta,destino,campos,anexos:[{archivo,sha256}],acciones_especiales:[texto],condiciones}}. "
            "Un paquete listo exige campos reales vistos, evidencia aprobada y un destino oficial; si falta algo "
            "devuelve package:null e identifica la acción. Los archivos privados son referencias aprobadas, "
            "nunca el texto de una carpeta completa. Identifica pagos, tarjetas, firma, certificaciones y consentimientos en acciones_especiales. Una negativa sin motivo sigue siendo desconocida.",
            {
                "key": key,
                "case": cases[key],
                "profile": state["profile"],
                "brief": state["brief"],
                "previous": history["log"][-5:],
                "lessons": lessons[-30:],
                "mandate": Path("mandato.md").read_text(),
            },
        )
        if result["status"] not in {"avanzar", "aplazar", "descartar"}:
            raise ValueError("La evaluación no determinó el siguiente paso.")
        for field in ("reason", "next"):
            text(result[field])
        for field in ("observation", "scope", "evidence", "next_trial"):
            text(result["learning"][field])
        qualify(result)
        return {"decision": result}

    def act(state):
        key = state["selected"]
        status = ledger("ver", key)
        try:
            adapters = bindings(settings, key)
        except (OSError, ValueError, TypeError) as error:
            return {
                "event": {
                    "status": "espera-founder",
                    "next": "Verificar la configuración de acceso al proveedor.",
                    "due": tomorrow(),
                    "note": str(error),
                }
            }
        package_path, _ = history_case(key)
        package_path = package_path.with_suffix(".paquete.json")
        if status in {"incierto", "confirmado"}:
            event = {
                "status": "espera-proveedor",
                "next": "Conciliar con el proveedor",
                "due": tomorrow(),
                "note": "Hay un intento previo. Solo procede consultar su estado.",
            }
            if "verify" in adapters:
                # Una consulta requiere que su cuenta y destino estén autorizados aun tras reiniciar.
                if not package_path.is_file():
                    return {"event": event}
                package = load(package_path)
                try:
                    check_read_scope(adapters, package)
                    reply = operator.adapter(
                        adapters, "verify", {k: package[k] for k in ("clave", "cuenta", "destino")}
                    )
                except (ValueError, RuntimeError, OSError, KeyError, subprocess.SubprocessError) as error:
                    event.update(next="Revisar la conexión de consulta con el titular.", note=str(error))
                    return {"event": event}
                ext = reply.get("status")
                if ext in {"submitted", "approved", "rejected"}:
                    ref = text(reply["reference"])
                    if status == "incierto":
                        ledger("confirmar", key, ref)
                    event.update(
                        status={
                            "approved": "aprobado",
                            "rejected": "rechazado",
                            "submitted": "espera-proveedor",
                        }[ext],
                        note="Respuesta del proveedor",
                        reference=ref,
                        reason=reply.get("reason") or "desconocido",
                    )
            return {"event": event}
        decision = state["decision"]
        if decision["status"] in {"conciliar", "bloqueado"}:
            return {
                "event": {
                    "status": "revisar",
                    "due": tomorrow(),
                    "next": "Revisar la fuente o los permisos antes de avanzar.",
                    "note": decision.get("reason") or "El registro cambió. Volver a evaluar.",
                }
            }
        event = {
            "status": "descartado" if decision["status"] == "descartar" else "espera-founder",
            "next": decision["next"],
            "due": future(decision.get("due")),
            "note": decision["reason"],
        }
        if decision["status"] == "avanzar" and decision.get("package"):
            package = decision["package"]
            if (
                package["clave"] != key
                or not isinstance(package.get("campos"), dict)
                or not package["campos"]
                or not text(package["cuenta"])
                or not web(package["destino"])
            ):
                raise ValueError("El paquete no corresponde al caso o le faltan campos.")
            # Preservar los bytes de una versión aprobada que el founder ya dejó en el expediente.
            if not package_path.exists() or load(package_path) != package:
                save(package_path, package)
            event["package_file"] = str(package_path)
            if not {"submit", "verify"} <= adapters.keys() or not Path("permiso.json").is_file():
                event["next"] = (
                    "Revisar el paquete y habilitar envío y consulta para esta cuenta, o enviar personalmente."
                )
            elif decision["remaining"] or not state["brief"]["official"] or state["brief"]["gaps"]:
                event["next"] = "Resolver los campos o las condiciones pendientes antes de transmitir."
            elif not isinstance(package.get("acciones_especiales"), list):
                event["next"] = "Completar la revisión de consentimientos y acciones especiales del paquete."
            else:
                try:
                    check_read_scope(adapters, package)
                    check_attachments(package, settings.get("folder"))
                    ledger("reservar", key, "--paquete", str(package_path))
                except (OSError, ValueError, KeyError) as error:
                    event["next"] = str(error)
                    return {"event": event}
                # El intento es duradero ANTES del primer efecto. Jamás repetir un intento incierto.
                event.update(status="espera-proveedor", next="Verificar el recibo por lectura independiente.")
                try:
                    operator.adapter(adapters, "submit", package)
                except (ValueError, RuntimeError, OSError, KeyError, subprocess.SubprocessError) as error:
                    event["note"] = f"El intento quedó registrado. Conciliar: {error}"
                event["due"] = now()
        return {"event": event}

    def learn(state):
        key = state["selected"]
        path, record = history_case(key)
        event = state["event"]
        decision = state["decision"]
        # Registro idempotente ante caída entre la escritura del archivo y el checkpoint del nodo.
        digest = hashlib.sha256(json.dumps([event, decision], sort_keys=True).encode()).hexdigest()
        if not record["log"] or record["log"][-1]["id"] != digest:
            record["log"].append(
                {"id": digest, "at": now(), "event": event, "decision": decision, "sources": state["brief"]}
            )
            save(path, record)
        item = {**state["cases"][key], "status": event["status"], "due": event["due"], "next": event["next"]}
        if decision.get("learning"):
            item["lesson"] = {**decision["learning"], "key": key, "at": now()}
        if event.get("reference"):
            item["lesson"] = {
                "observation": event["status"],
                "scope": key,
                "evidence": event["reference"],
                "next_trial": "Contrastar el resultado documentado en la próxima evaluación.",
                "reason": event.get("reason") or "desconocido",
                "at": now(),
            }
        return {
            "cases": {**state["cases"], key: item},
            "seen": state["seen"] + [key],
            "remaining": state["remaining"] - 1,
        }

    def bounded_case_node(node, action):
        def run(state):
            key = state["selected"]
            path, record = history_case(key)
            try:
                result = action(state)
            except (
                KeyError,
                TypeError,
                ValueError,
                RuntimeError,
                OSError,
                subprocess.SubprocessError,
            ) as error:
                if Path("PAUSA").exists() or not Path("mandato.md").is_file():
                    raise
                failure = record.get("failure", {})
                attempts = failure.get("attempts", 0) + 1 if failure.get("node") == node else 1
                note = f"{node}: {type(error).__name__}. Revisa acceso, fuente o formato de la respuesta."
                record["failure"] = {"node": node, "attempts": attempts, "at": now(), "note": note}
                save(path, record)
                if attempts < 2:
                    raise
                return (
                    {"brief": {"blocked": note}}
                    if node == "investigate"
                    else {"decision": {"status": "bloqueado", "reason": note}}
                )
            if record.get("failure", {}).get("node") == node:
                del record["failure"]
                save(path, record)
            return result

        return run

    workflow = StateGraph(State)
    for name, action in (
        ("public", public),
        ("profile", profile),
        ("refresh", refresh),
        ("select", select),
        ("investigate", investigate),
        ("decide", decide),
        ("act", act),
        ("learn", learn),
    ):
        workflow.add_node(
            name, bounded_case_node(name, action) if name in {"investigate", "decide"} else action
        )
    workflow.add_edge(START, "public")
    workflow.add_edge("public", "profile")
    workflow.add_edge("profile", "refresh")
    workflow.add_edge("refresh", "select")
    workflow.add_conditional_edges("select", lambda s: "investigate" if s.get("selected") else END)
    workflow.add_edge("investigate", "decide")
    workflow.add_edge("decide", "act")
    workflow.add_edge("act", "learn")
    workflow.add_conditional_edges("learn", lambda s: "select" if s["remaining"] > 0 else END)
    return workflow.compile(checkpointer=saver)


def available_names():
    try:
        return [r["datos"]["program"] for r in catalogue("ver")["oportunidades"] if r["presente"]]
    except ValueError:
        return []


def prior_keys():
    if not Path("envios.sqlite3").is_file():
        return []
    with sqlite3.connect("envios.sqlite3") as db:
        return [r[0] for r in db.execute("SELECT DISTINCT clave FROM eventos")]


def bindings(settings, key):
    if not settings.get("adapters"):
        return {}
    path = Path(settings["adapters"])
    if not path.is_absolute() or path.resolve().is_relative_to(Path.cwd()):
        raise ValueError("Configura los adaptadores fuera del expediente privado.")
    return load(path).get(key, {})


def check_read_scope(binding, package):
    if binding.get("cuenta") != package["cuenta"] or package["destino"] not in binding.get("destinos", []):
        raise ValueError("El adaptador no señala la cuenta y destino del paquete.")
    end = datetime.fromisoformat(binding["hasta"])
    if end.utcoffset() is None or end.timestamp() <= time.time():
        raise ValueError("Venció el permiso de consulta al proveedor.")


@contextmanager
def opened(operator, catalogue_file=None):
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
    except ImportError as error:
        raise ValueError(
            "Instala las dependencias de tfdfunding/requirements.txt en Python 3.11+."
        ) from error
    settings = context_settings()
    verify_owner(settings["site"], initialize=True)
    with SqliteSaver.from_conn_string(FLOW_DB) as saver:
        yield graph(saver, operator, settings, catalogue_file)


def tick(operator, count, catalogue_file=None):
    with opened(operator, catalogue_file) as runner:
        snapshot = runner.get_state(CONFIG)
        # Una excepción entre nodos deja una tarea pendiente. LangGraph retoma ese nodo, con el ledger intacto.
        initial = None if snapshot.next else {"remaining": count, "seen": [], "selected": ""}
        state = runner.invoke(initial, CONFIG, durability="sync")
        return {"worked": state.get("seen", []), "cases": len(state.get("cases", {}))}


@contextmanager
def locked():
    with open(".ciclo.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Ya hay un ciclo activo para esta empresa.") from None
        yield lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("iniciar")
    init.add_argument("--empresa", required=True, help="Sitio público oficial")
    init.add_argument("--carpeta", type=Path, help="Carpeta privada elegida por el titular")
    init.add_argument("--adaptadores", type=Path, help="Configuración externa de conexiones por programa")
    commands.add_parser("estado")
    wake = commands.add_parser("retomar")
    wake.add_argument("clave")
    args = parser.parse_args()
    os.umask(0o077)
    if not Path("mandato.md").is_file():
        parser.error("Abre el expediente privado de la empresa con mandato.md.")
    try:
        with locked():
            if args.command == "iniciar":
                site = web(args.empresa).rstrip("/")
                settings = context_settings() if SETTINGS.is_file() else {}
                if settings and site != settings["site"]:
                    raise ValueError("Esta carpeta ya pertenece a otra empresa.")
                verify_owner(site)
                settings["site"] = site
                if args.carpeta:
                    folder = args.carpeta.resolve(strict=True)
                    if (
                        not folder.is_dir()
                        or Path.cwd().is_relative_to(folder)
                        or folder.is_relative_to(Path.cwd() / "casos")
                    ):
                        raise ValueError(
                            "Elige solo la carpeta de fuentes, separada del expediente y sus casos."
                        )
                    settings["folder"] = str(folder)
                if args.adaptadores:
                    path = args.adaptadores.resolve(strict=True)
                    if not path.is_file() or path.is_relative_to(Path.cwd()):
                        raise ValueError("Elige un archivo de adaptadores protegido fuera del expediente.")
                    settings["adapters"] = str(path)
                save(SETTINGS, settings)
                print("Expediente inicializado. El primer turno investiga el sitio público.")
                return
            with opened(Operator(time.time() + 60)) as runner:
                snapshot = runner.get_state(CONFIG)
                cases = snapshot.values.get("cases", {})
                if args.command == "estado":
                    print(
                        json.dumps(
                            {"proximo_nodo": snapshot.next, "casos": cases}, ensure_ascii=False, indent=2
                        )
                    )
                    return
                if snapshot.next:
                    raise ValueError("Retoma primero el nodo pendiente con ciclo.py.")
                if args.clave not in cases or cases[args.clave]["status"] in FINAL:
                    raise ValueError("Se requiere un caso abierto existente.")
                updated = {**cases, args.clave: {**cases[args.clave], "due": ""}}
                runner.update_state(CONFIG, {"cases": updated, "remaining": 0}, as_node="learn")
                print("Caso disponible para revisar en el siguiente turno.")
    except (ValueError, OSError, KeyError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

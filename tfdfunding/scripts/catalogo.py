"""Actualiza el índice público de TFD dentro del expediente privado de una empresa."""
import argparse
from contextlib import closing
from datetime import date, datetime, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SITE = "https://thefoundersdegree.com/hackathon/"
FEED = SITE + "oportunidades.json"
LIMIT = 8 * 1024 * 1024
DATABASE = "catalogo-web.sqlite3"
TEXT_FIELDS = ("id", "program", "route", "sourceUrl", "benefit", "context", "layer", "pageUrl")


def validated_url(value):
    if not isinstance(value, str):
        raise ValueError("Se esperaba un enlace web público.")
    url = urlsplit(value)
    if url.scheme not in ("https", "http") or not url.hostname or url.username or url.password:
        raise ValueError("Se esperaba un enlace web público.")
    return value


def required_text(record, names):
    if not isinstance(record, dict) or any(not isinstance(record.get(k), str) or not record[k].strip()
                                           for k in names):
        raise ValueError("Faltan campos de texto en el nivel o consejo del catálogo.")
    return {k: record[k] for k in names}


def checked_levels(levels):
    if not isinstance(levels, list) or not levels:
        raise ValueError("Se esperaba una lista de niveles del beneficio.")
    result = []
    for row in levels:
        level = required_text(row, ("access", "kind", "funding", "benefit"))
        limit = row.get("maximumUsd")
        if limit is not None and (type(limit) not in (int, float) or not math.isfinite(limit) or limit < 0):
            raise ValueError("El máximo de un nivel debe ser una cantidad no negativa o null.")
        result.append({**level, "maximumUsd": limit})
    return result


def checked_advice(value):
    advice = required_text(value, ("tip", "evidence", "fallback", "sourceUrl"))
    validated_url(advice["sourceUrl"])
    if "verifiedOn" in value:
        advice.update(required_text(value, ("verifiedOn",)))
        date.fromisoformat(advice["verifiedOn"])
    if "community" in value:
        community = required_text(value["community"], ("note", "url"))
        validated_url(community["url"])
        advice["community"] = community
    return advice


def load_feed(file):
    request = Request(FEED, headers={"User-Agent": f"TFD-Funding/2.0 (+{SITE})", "Accept": "application/json"})
    with (file.open("rb") if file else urlopen(request, timeout=20)) as src:
        raw = src.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("El catálogo excede 8 MiB.")
    feed = json.loads(raw)
    if (not isinstance(feed, dict) or type(feed.get("schemaVersion")) is not int
            or feed["schemaVersion"] != 1 or feed.get("source") != SITE):
        raise ValueError("Fuente o versión de catálogo inesperada.")
    rows = feed.get("opportunities")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Catálogo vacío o incompleto.")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or any(not isinstance(row.get(k), str) for k in TEXT_FIELDS):
            raise ValueError("Faltan campos de texto en una oportunidad.")
        if any(not row[k].strip() for k in ("id", "program", "route", "sourceUrl", "pageUrl")):
            raise ValueError("Oportunidad sin identificador, programa, vía o enlace.")
        key = row["id"]
        if key in result:
            raise ValueError("Hay identificadores repetidos.")
        if not isinstance(row.get("filters"), list) or not all(isinstance(v, str) for v in row["filters"]):
            raise ValueError("Filtros de oportunidad inválidos.")
        fields = {k: row[k] for k in TEXT_FIELDS}
        fields["filters"] = sorted(set(row["filters"]))
        for k in ("type", "access", "secondarySourceUrl"):
            if k in row:
                if not isinstance(row[k], str):
                    raise ValueError("Campo público opcional inválido.")
                fields[k] = row[k]
        for k in ("sourceUrl", "pageUrl", "secondarySourceUrl"):
            if k in fields:
                validated_url(fields[k])
        if "levels" in row:
            fields["levels"] = checked_levels(row["levels"])
        if "advice" in row:
            fields["advice"] = checked_advice(row["advice"])
        result[key] = json.dumps(fields, ensure_ascii=False, sort_keys=True)
    return result


def latest(db):
    return {key: (kind, data) for key, kind, data in db.execute("""
        SELECT id, tipo, datos FROM cambios
        WHERE rowid IN (SELECT max(rowid) FROM cambios GROUP BY id)""")}


def refresh(db, rows, stamp, origin):
    current = latest(db)
    updates = {}
    for key, data in rows.items():
        previous = current.get(key)
        if previous is None:
            updates[key] = ("nueva", data)
        elif previous[0] == "ausente":
            updates[key] = ("reaparecida", data)
        elif previous[1] != data:
            updates[key] = ("modificada", data)
    for key, (kind, data) in current.items():
        if key not in rows and kind != "ausente":
            updates[key] = ("ausente", data)
    db.executemany("INSERT INTO cambios VALUES (?,?,?,?)",
                   ((key, stamp, kind, data) for key, (kind, data) in updates.items()))
    db.execute("INSERT INTO consultas VALUES (?,?,?)", (stamp, origin, len(rows)))
    return {"consulta": stamp, "origen": origin, "presentes": len(rows),
            "cambios": {key: kind for key, (kind, _) in updates.items()}}


def run(action, file=None, key=None, changes=False):
    path = Path(DATABASE)
    if action == "ver":
        if not path.is_file():
            raise ValueError("Aún no hay una copia local. Actualiza el catálogo primero.")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            when, origin, count = db.execute("SELECT * FROM consultas ORDER BY rowid DESC LIMIT 1").fetchone()
            if changes:
                return {"consulta": when, "origen": origin, "presentes": count, "cambios": dict(db.execute(
                    "SELECT id,tipo FROM cambios WHERE fecha=? ORDER BY id", (when,)))}
            if key:
                records = [{"fecha": dt, "tipo": kind, "datos": json.loads(data)}
                           for dt, kind, data in db.execute(
                               "SELECT fecha,tipo,datos FROM cambios WHERE id=? ORDER BY rowid", (key,))]
                if not records:
                    raise ValueError("Identificador desconocido.")
                return {"id": key, "historial": records}
            return {"ultimaConsulta": when, "origen": origin, "presentes": count, "oportunidades": [
                {"presente": kind != "ausente", "datos": json.loads(data)}
                for kind, data in latest(db).values()]}
    if not Path("mandato.md").is_file():
        raise ValueError("Abre el expediente de la empresa con mandato.md antes de actualizar.")
    os.umask(0o077)
    with closing(sqlite3.connect(path, timeout=30)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = load_feed(file)
        db.execute("CREATE TABLE IF NOT EXISTS cambios (id TEXT, fecha TEXT, tipo TEXT, datos TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS cambios_id ON cambios (id)")
        db.execute("CREATE TABLE IF NOT EXISTS consultas (fecha TEXT, origen TEXT, presentes INTEGER)")
        stamp = datetime.now(timezone.utc).isoformat()
        return refresh(db, rows, stamp, "archivo local" if file else FEED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="accion", required=True)
    commands.add_parser("actualizar").add_argument("--archivo", type=Path, help="JSON completo descargado de TFD")
    view = commands.add_parser("ver").add_mutually_exclusive_group()
    view.add_argument("--id", help="Historial público de una vía")
    view.add_argument("--cambios", action="store_true", help="Diferencias de la última consulta")
    args = parser.parse_args()
    try:
        result = run(args.accion, getattr(args, "archivo", None), getattr(args, "id", None),
                     getattr(args, "cambios", False))
    except (ValueError, OSError, sqlite3.Error, URLError) as error:
        sys.exit(f"No se pudo leer o actualizar el catálogo: {error}")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

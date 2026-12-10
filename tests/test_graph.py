"""Trayectorias reales de LangGraph, proveedor y razonamiento simulados. Sin envíos reales."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "tfdfunding/scripts"
sys.path.insert(0, str(SCRIPTS))
import flujo
from operador import local_context, save
from test_catalogue import feed, opportunity

KEY = "acme/nube/2027"
SECOND = "acme/voz/2027"
SITE = "https://example.org"
FIELD = {"fact": "Dato simulado", "source": SITE, "date": "2026-12-10", "certainty": "confirmado"}


class SimulatedFounderTools:
    def __init__(self):
        self.calls = []
        self.submissions = 0
        self.mode = "normal"

    def ask(self, role, task, data, online=False):
        self.calls.append((role, data, online))
        if role == "empresa pública":
            return {"facts": [FIELD], "gaps": []}
        if role == "perfil privado":
            return {"facts": [FIELD], "gaps": [], "conflicts": []}
        if role == "nuevas convocatorias":
            return {"routes": []}
        if role == "prioridad":
            known = {r["id"] for r in data["rows"]}
            c = [
                {
                    "key": KEY,
                    "ids": [i for i in ("nube", "referido") if i in known],
                    "name": "Nube",
                    "reason": "Sustituye gasto real.",
                },
                {
                    "key": SECOND,
                    "ids": ["voz"] if "voz" in known else [],
                    "name": "Voz",
                    "reason": "Prueba de voz.",
                },
            ]
            return {"candidates": [i for i in c if i["ids"]]}
        if role == "convocatoria pública":
            if self.mode == "blocked" and data["program"] == "Nube":
                raise RuntimeError("Portal en mantenimiento")
            if self.mode == "crash-once":
                self.mode = "normal"
                raise RuntimeError("interrupción simulada")
            official = {
                **FIELD,
                "source": "https://reddit.example/invento"
                if self.mode == "rumor"
                else "https://piloto.example/bases",
            }
            return {"official": [official], "community": [], "fields": ["proyecto"], "gaps": []}
        if role == "valor y solicitud":
            k = data["key"]
            return {
                "status": "avanzar" if k == KEY else "descartar",
                "reason": "Comprobado en fuente de ensayo",
                "remaining": [],
                "next": "Revisar el resultado",
                "due": flujo.tomorrow(),
                "worth": {
                    "eligibility": "cumple",
                    "kind": "credito",
                    "usable": 500,
                    "cost": 0,
                    "unit": "USD",
                    "alternative": "gasto ordinario",
                    "evidence": "factura ficticia",
                    "effort_hours": 2,
                },
                "learning": {
                    "observation": "Consumo real inferior al techo",
                    "scope": k,
                    "evidence": "gasto del mes",
                    "next_trial": "Comparar el siguiente crédito con consumo verificado.",
                },
                "package": {
                    "clave": k,
                    "cuenta": "empresa",
                    "destino": SITE,
                    "campos": {"proyecto": "ejemplo"},
                    "acciones_especiales": [],
                    "anexos": [],
                    "condiciones": "sin coste",
                }
                if k == KEY
                else None,
            }
        raise AssertionError(role)

    def adapter(self, paths, action, package):
        if action == "submit":
            self.submissions += 1
            if self.mode == "lost-receipt":
                raise TimeoutError("Proveedor aceptó; respuesta perdida.")
            return {"key": KEY, "status": "submitted", "reference": "folio-no-verificado"}
        if self.mode == "unknown":
            return {"key": KEY, "status": "unknown"}
        return {"key": KEY, "status": "rejected", "reference": "recibo-proveedor", "reason": ""}


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        root = Path(tmp.name)
        work = root / "expediente"
        work.mkdir()
        os.chdir(work)
        self.inputs = root / "fuentes"
        self.inputs.mkdir()
        (self.inputs / "contexto.md").write_text("PRIVATE-FIXTURE")
        (self.inputs / "pendiente.pdf").write_text("ejemplo")
        (work / "mandato.md").write_text("Investigar y preparar")
        self.config = root / "conexion.json"
        self.config.write_text("{}")
        save(flujo.SETTINGS, {"site": SITE, "folder": str(self.inputs), "adapters": str(self.config)})
        self.catalogue = root / "catalogo.json"
        self.catalogue.write_bytes(feed([opportunity(k) for k in ["nube", "referido", "voz"]]))
        self.operator = SimulatedFounderTools()

    def tick(self, count=3):
        return flujo.tick(self.operator, count, self.catalogue)

    def state(self):
        with flujo.opened(self.operator) as g:
            return g.get_state(flujo.CONFIG)

    def authorize(self):
        end = flujo.tomorrow()
        grant = {
            "id": "prueba",
            "evidencia": "AUTORIZADO",
            "modo": "delegado",
            "desde": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            "hasta": end,
            "cuenta": "empresa",
            "rutas": {KEY: [SITE]},
            "max_envios": 1,
        }
        save("permiso.json", grant)
        save(
            self.config,
            {
                KEY: {
                    "cuenta": "empresa",
                    "destinos": [SITE],
                    "hasta": end,
                    "submit": "mock",
                    "verify": "mock",
                }
            },
        )

    def test_public_before_private_and_one_case_at_a_time_learning(self):
        self.assertEqual(self.tick()["worked"], [KEY, SECOND])
        calls = self.operator.calls
        self.assertEqual([role for role, _, _ in calls][:2], ["empresa pública", "perfil privado"])
        self.assertEqual(calls[0][1], {"site": SITE})
        self.assertTrue(all("PRIVATE-FIXTURE" not in json.dumps(data) for _, data, online in calls if online))
        self.assertIn("PRIVATE-FIXTURE", json.dumps(calls[1][1]))
        self.assertIn("pendiente.pdf", Path("perfil.json").read_text())
        decisions = [data for role, data, _ in calls if role == "valor y solicitud"]
        self.assertEqual(decisions[1]["lessons"][0]["key"], KEY)
        cases = self.state().values["cases"]
        self.assertEqual(cases[KEY]["status"], "espera-founder")
        self.assertEqual(cases[SECOND]["status"], "descartado")
        self.assertEqual(cases[KEY]["ids"], ["nube", "referido"])
        self.assertEqual(self.operator.submissions, 0)

    def test_lost_receipt_does_not_block_other_case_or_resubmit_after_restart(self):
        self.authorize()
        self.operator.mode = "lost-receipt"
        self.assertEqual(self.tick()["worked"], [KEY, SECOND])
        self.assertEqual(flujo.ledger("ver", KEY), "incierto")
        self.operator.mode = "normal"
        self.assertEqual(self.tick()["worked"], [KEY])
        self.assertEqual(self.operator.submissions, 1)
        self.assertEqual(flujo.ledger("ver", KEY), "confirmado")
        case = self.state().values["cases"][KEY]
        self.assertEqual(case["status"], "rechazado")
        self.assertEqual(case["lesson"]["reason"], "desconocido")

    def test_checkpoint_resumes_failed_node_without_repeating_company_profile(self):
        self.operator.mode = "crash-once"
        with self.assertRaisesRegex(RuntimeError, "interrupción"):
            self.tick(1)
        self.assertEqual(self.state().next, ("investigate",))
        self.assertEqual(self.tick(1)["worked"], [KEY])
        roles = [r for r, _, _ in self.operator.calls]
        self.assertEqual(roles.count("empresa pública"), 1)
        self.assertEqual(roles.count("perfil privado"), 1)
        self.assertEqual(roles.count("convocatoria pública"), 2)

    def test_manual_handoff_requeues_only_open_case(self):
        self.tick()
        self.assertEqual(self.tick()["worked"], [])

        def wake(key):
            return subprocess.run(
                [sys.executable, SCRIPTS / "flujo.py", "retomar", key],
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(wake(KEY).returncode, 0)
        self.assertNotEqual(wake(SECOND).returncode, 0)
        self.assertEqual(self.tick()["worked"], [KEY])

    def test_serial_lock_and_checked_route_research(self):
        with flujo.locked(), self.assertRaisesRegex(ValueError, "activo"), flujo.locked():
            self.fail("Se concedió dos veces el candado")
        tips = flujo.collect_tips(
            {
                "name": "Fund for Innovation in Development",
                "ids": ["programa-fund-for-innovation-in-development"],
            }
        )
        self.assertTrue(any(row["program"] == "FID" and row["source"].startswith("https://") for row in tips))
        self.assertFalse(
            flujo.collect_tips({"name": "ElevenLabs Creator", "ids": ["evento-elevenlabs-creator"]})
        )

    def test_unprofitable_credit_and_unknown_equity_cannot_cross_to_action(self):
        base = {
            "eligibility": "cumple",
            "kind": "credito",
            "usable": 80,
            "cost": 100,
            "unit": "USD",
            "alternative": "uso actual",
            "evidence": "factura y condición obligatoria",
        }
        for update, status in (
            ({}, "descartar"),
            ({"usable": None}, "aplazar"),
            ({"eligibility": "sin_evidencia", "usable": 200000}, "aplazar"),
            ({"eligibility": "no_cumple", "usable": 200000}, "descartar"),
        ):
            result = {"status": "avanzar", "worth": {**base, **update}, "package": {"campos": {"a": "b"}}}
            flujo.qualify(result)
            self.assertEqual(result["status"], status)
            self.assertIsNone(result["package"])

    def test_repeated_case_failure_parks_it_and_continues_different_program(self):
        self.operator.mode = "blocked"
        with self.assertRaisesRegex(RuntimeError, "mantenimiento"):
            self.tick()
        self.assertEqual(self.tick()["worked"], [KEY, SECOND])
        cases = self.state().values["cases"]
        self.assertEqual(cases[KEY]["status"], "revisar")
        self.assertEqual(cases[SECOND]["status"], "descartado")

    def test_untrusted_forum_claim_cannot_be_used_as_official_eligibility(self):
        self.authorize()
        self.operator.mode = "rumor"
        self.tick()
        self.assertFalse(any(role == "valor y solicitud" for role, _, _ in self.operator.calls))
        self.assertEqual(self.operator.submissions, 0)
        self.assertEqual(self.state().values["cases"][KEY]["status"], "revisar")

    def test_file_hash_and_explicit_special_permissions(self):
        with self.assertRaisesRegex(ValueError, "Cambió"):
            flujo.check_attachments(
                {"anexos": [{"archivo": "contexto.md", "sha256": "incorrecta"}]}, self.inputs
            )
        self.authorize()
        packet = Path("paquete.json")
        save(packet, {"clave": KEY, "destino": SITE, "cuenta": "empresa", "acciones_especiales": ["pago"]})
        with self.assertRaisesRegex(ValueError, "especial"):
            flujo.ledger("reservar", KEY, "--paquete", str(packet))
        self.assertEqual(flujo.ledger("ver", KEY), "libre")

    def test_office_formats_extract_text_and_ignore_external_relationships(self):
        for filename, inner in (
            ("deck.pptx", "ppt/slides/slide1.xml"),
            ("contexto.docx", "word/document.xml"),
        ):
            with zipfile.ZipFile(self.inputs / filename, "w") as doc:
                doc.writestr(inner, '<doc xmlns:t="urn:demo"><t:t>Evidencia operativa</t:t></doc>')
                doc.writestr("_rels/.rels", '<link Target="https://outside.example"/>')
        content = local_context(self.inputs)
        self.assertEqual(content["files"]["deck.pptx"], "Evidencia operativa")
        self.assertEqual(content["files"]["contexto.docx"], "Evidencia operativa")
        self.assertIn("pendiente.pdf", content["pending"])

    @unittest.skipUnless(shutil.which("pdftotext"), "pdftotext no está instalado en este host")
    def test_text_pdf_is_read_locally(self):
        stream = b"BT /F1 12 Tf 20 100 Td (Dossier de la empresa) Tj ET"
        parts = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 220 160] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        ]
        pdf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for number, part in enumerate(parts, start=1):
            offsets.append(len(pdf))
            pdf += b"%d 0 obj\n" % number + part + b"\nendobj\n"
        xref = len(pdf)
        pdf += b"xref\n0 6\n0000000000 65535 f \n"
        for offset in offsets[1:]:
            pdf += b"%010d 00000 n \n" % offset
        pdf += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
        (self.inputs / "deck.pdf").write_bytes(pdf)
        self.assertIn("Dossier de la empresa", local_context(self.inputs)["files"]["deck.pdf"])

    def test_partial_restore_cannot_run_or_rebind_another_company(self):
        self.tick(1)
        flujo.SETTINGS.unlink()
        for command in (
            [SCRIPTS / "flujo.py", "iniciar", "--empresa", "https://another.example"],
            [
                SCRIPTS / "ciclo.py",
                "--una-vez",
                "--cada-horas",
                "24",
                "--ciclos",
                "1",
                "--hasta",
                flujo.tomorrow(),
            ],
        ):
            run = subprocess.run([sys.executable, *command], capture_output=True, text=True, check=False)
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(flujo.SETTINGS.exists())
        with sqlite3.connect(flujo.FLOW_DB) as db:
            self.assertEqual(db.execute("SELECT sitio FROM empresa_propietaria").fetchone()[0], SITE)

"""Regresión con dos ciclos fechados; ningún envío llama a un proveedor."""
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "tfdfunding/scripts"
sys.path.insert(0, str(SCRIPTS))
import catalogo


def opportunity(key, **updates):
    row = {"id": key, "program": "Piloto", "route": key, "sourceUrl": "https://piloto.example/",
           "benefit": "Prueba pública", "context": "Vía ordinaria", "filters": ["piloto"],
           "layer": "programa", "pageUrl": catalogo.SITE + "#" + key}
    row.update(updates)
    return row


def feed(rows):
    return json.dumps({"schemaVersion": 1, "source": catalogo.SITE, "opportunities": rows}).encode()


@contextmanager
def on_date(iso):
    with patch.object(catalogo, "datetime") as mock_time:
        mock_time.now.return_value = datetime.fromisoformat(iso)
        yield


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(directory.name)
        Path("mandato.md").write_text("Alcance ficticio")
        self.file = Path("web.json")

    def write(self, rows):
        self.file.write_bytes(feed(rows))
        return catalogo.run("actualizar", self.file)

    def ledger(self, *args):
        return subprocess.run([sys.executable, SCRIPTS / "envio.py", *args], capture_output=True, text=True)

    def test_two_cycles_preserve_private_decision_and_receipt(self):
        a, b, c = [opportunity(key) for key in ("demo", "demo--referido", "piloto")]
        with on_date("2026-12-01T10:00:00+00:00"), patch.object(catalogo, "urlopen",
                return_value=BytesIO(feed([a, b]))) as get:
            first = catalogo.run("actualizar")
        get.assert_called_once()
        request = get.call_args.args[0]
        self.assertEqual(request.full_url, catalogo.FEED)
        self.assertEqual(request.get_header("Accept"), "application/json")
        self.assertEqual(request.get_header("User-agent"), f"TFD-Funding/2.0 (+{catalogo.SITE})")
        self.assertEqual(get.call_args.kwargs["timeout"], 20)
        self.assertEqual(first["cambios"], {"demo": "nueva", "demo--referido": "nueva"})
        case = Path("expediente.md")
        private = "demo y demo--referido = empresa/piloto/ronda1; avanzar; responsable Ana."
        case.write_text(private)
        self.assertEqual(self.ledger("heredar", "empresa/piloto/ronda1", "envío simulado").returncode, 0)
        self.assertEqual(self.ledger("confirmar", "empresa/piloto/ronda1", "RECIBO-DEMO").returncode, 0)
        with on_date("2026-12-08T10:00:00+00:00"):
            second = self.write([dict(a, context="Ronda cerrada en la fuente"), c])
        self.assertEqual(second["cambios"], {"demo": "modificada", "demo--referido": "ausente", "piloto": "nueva"})
        self.assertEqual(catalogo.run("ver", changes=True), second)
        self.assertEqual([v["fecha"][:10] for v in catalogo.run("ver", key="demo")["historial"]],
                         ["2026-12-01", "2026-12-08"])
        self.assertEqual(self.write([dict(a, context="Ronda cerrada en la fuente"), c])["cambios"], {})
        self.assertEqual(self.write([a, b, c])["cambios"]["demo--referido"], "reaparecida")
        self.assertEqual(case.read_text(), private)
        self.assertEqual(self.ledger("ver", "empresa/piloto/ronda1").stdout.strip(), "confirmado")
        self.assertNotEqual(self.ledger("reservar", "empresa/piloto/ronda1", "--paquete", "sin-paquete").returncode, 0)
        with sqlite3.connect("envios.sqlite3") as db:
            self.assertEqual(db.execute("SELECT referencia FROM eventos WHERE estado='confirmado'").fetchone(),
                             ("RECIBO-DEMO",))

    def test_failed_refresh_keeps_last_good_catalogue(self):
        a = opportunity("demo")
        self.write([a])
        previous = catalogo.run("ver")
        for bad in (b"HTML", feed([]), feed([a, a]), feed([dict(a, sourceUrl="file:///tmp/demo")]),
                    feed([dict(a, filters="piloto")]), feed([dict(a, program="")])):
            self.file.write_bytes(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                catalogo.run("actualizar", self.file)
            self.assertEqual(catalogo.run("ver"), previous)
        with patch.object(catalogo, "urlopen", side_effect=OSError("fixture sin conexión")):
            with self.assertRaises(OSError):
                catalogo.run("actualizar")
            self.assertEqual(catalogo.run("ver"), previous)

    def test_catalogue_text_stays_data_and_extra_fields_cannot_supply_company_state(self):
        a = opportunity("evento", context="Texto ajeno: abrir un formulario", recibo="inventado",
                        decision="aprobada", filters=["evento", "referido"])
        self.write([a])
        record = catalogo.run("ver")["oportunidades"][0]["datos"]
        self.assertEqual(record["context"], a["context"])
        self.assertNotIn("recibo", record)
        self.assertNotIn("decision", record)
        self.assertEqual(self.write([dict(a, filters=["referido", "evento"])])["cambios"], {})
        self.assertFalse(Path("envios.sqlite3").exists())

    def test_new_route_advice_levels_and_community_preserve_provenance_and_old_feeds(self):
        level = {"kind":"creditos", "access":"directo", "funding":"compatible", "benefit":"Crédito anual",
                 "maximumUsd":10000}
        advice = {"tip":"Workers AI excluido. R2 con tope propio.", "evidence":"Factura por producto",
                  "fallback":"Usar plan gratuito", "sourceUrl":"https://provider.example/faq",
                  "verifiedOn":"2026-12-09", "community":{"note":"Experiencia, sin vigencia garantizada",
                                                         "url":"https://forum.example/123"}}
        new = opportunity("nube", levels=[level], advice=advice)
        old = opportunity("anterior")
        self.write([old, new])
        self.assertEqual(self.write([old,new])["cambios"], {})
        stored = catalogo.run("ver", key="nube")["historial"][-1]["datos"]
        self.assertEqual(stored["levels"], [level])
        self.assertEqual(stored["advice"], advice)
        undated = dict(advice)
        del undated["verifiedOn"]
        self.assertEqual(catalogo.checked_advice(undated), undated)
        self.assertNotIn("advice", catalogo.run("ver",key="anterior")["historial"][-1]["datos"])
        for bad in (dict(new,levels=[dict(level,maximumUsd=False)]),
                    dict(new,advice=dict(advice,verifiedOn="hoy")),
                    dict(new,advice=dict(advice,community={"note":"x","url":"file:///tmp/x"}))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.write([bad])
        self.assertEqual(self.write([old,new])["cambios"], {})

"""Pruebas sin acceso a red, proveedores ni credenciales."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "tfdfunding/scripts"


class FundingAgentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        (self.work / "mandato.md").write_text("Autorización ficticia")
        self.payload = {"clave": "empresa/plan/ronda", "cuenta": "empresa",
                        "destino": "https://example.org/apply", "campos": {"ingresos": 0}}
        self.packet = self.work / "paquete.json"
        self.packet.write_text(json.dumps(self.payload))
        now = datetime.now(timezone.utc)
        self.permit = {"id": "demo", "evidencia": "ref", "modo": "individual",
                       "desde": (now - timedelta(hours=1)).isoformat(),
                       "hasta": (now + timedelta(hours=1)).isoformat(), "cuenta": "empresa",
                       "rutas": {self.payload["clave"]: [self.payload["destino"]],
                                 "empresa/plan/dos": ["https://example.net/apply"]}, "max_envios": 1,
                       "versiones": {self.payload["clave"]: hashlib.sha256(self.packet.read_bytes()).hexdigest()}}
        self.save_permit()

    def save_permit(self):
        (self.work / "permiso.json").write_text(json.dumps(self.permit))

    def action(self, verb, *args):
        return subprocess.run([sys.executable, SCRIPTS / "envio.py", verb,
                               self.payload["clave"], *args], cwd=self.work,
                              capture_output=True, text=True)

    def reserve(self):
        return self.action("reservar", "--paquete", self.packet).returncode

    def test_simultaneous_submit_and_receipt(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.reserve(), range(2)))
        self.assertEqual(sum(code == 0 for code in results), 1)
        self.assertEqual(self.action("ver").stdout.strip(), "incierto")
        self.assertEqual(self.action("confirmar", "folio-ficticio").returncode, 0)
        self.assertNotEqual(self.reserve(), 0)
        self.assertEqual(self.action("ver").stdout.strip(), "confirmado")

    def test_changed_packet_manual_expired_and_paused(self):
        self.packet.write_text(json.dumps(self.payload, indent=2))
        self.assertNotEqual(self.reserve(), 0)
        for mode in ("manual", "delegado"):
            self.permit["modo"] = mode
            if mode == "delegado":
                self.permit["hasta"] = self.permit["desde"]
            self.save_permit()
            self.assertNotEqual(self.reserve(), 0)
        (self.work / "PAUSA").touch()
        self.assertNotEqual(self.reserve(), 0)
        self.assertEqual(self.action("ver").stdout.strip(), "libre")

    def test_inherited_then_reconciled_and_batch_cap(self):
        self.permit["modo"] = "delegado"
        self.save_permit()
        self.assertEqual(self.action("heredar", "clic-manual").returncode, 0)
        self.assertNotEqual(self.reserve(), 0)
        self.assertEqual(self.action("liberar", "portal-confirma-ausencia").returncode, 0)
        self.assertEqual(self.reserve(), 0)
        self.payload.update(clave="empresa/plan/dos", destino="https://example.net/apply")
        self.packet.write_text(json.dumps(self.payload))
        self.assertNotEqual(self.reserve(), 0)

    def test_batch_binds_destination_to_case_and_counts_manual_attempt(self):
        self.permit["modo"] = "delegado"
        self.save_permit()
        self.payload["destino"] = "https://example.net/apply"
        self.packet.write_text(json.dumps(self.payload))
        self.assertNotEqual(self.reserve(), 0)
        self.assertEqual(self.action("heredar", "portal", "--permiso-previo", "demo").returncode, 0)
        self.payload["clave"] = "empresa/plan/dos"
        self.packet.write_text(json.dumps(self.payload))
        self.assertNotEqual(self.reserve(), 0)

    def runner(self):
        stand_in = self.work / "codex"
        stand_in.write_text('#!/bin/sh\necho ok >> turns\nprintf "%s\\n" "$@" > args.txt\npwd > cwd.txt\n')
        stand_in.chmod(0o700)
        env = dict(os.environ, PATH=str(self.work) + os.pathsep + os.environ["PATH"])
        catalogue = self.work / "catalogo.json"
        catalogue.write_text(json.dumps({"schemaVersion": 1, "source": "https://thefoundersdegree.com/hackathon/",
            "opportunities": [{"id": "demo", "program": "Demo", "route": "Directa", "benefit": "Piloto",
            "context": "Prueba", "sourceUrl": "https://example.org/", "pageUrl": "https://example.org/",
            "filters": [], "layer": "data"}]}))
        cmd = [sys.executable, SCRIPTS / "ciclo.py", "--archivo-catalogo", catalogue, "--hasta", self.permit["hasta"],
               "--una-vez", "--cada-horas", "24", "--ciclos", "2"]
        return cmd, env

    def test_scheduler_restart_honours_interval_and_budget(self):
        cmd, env = self.runner()
        for count in ("2", "2", "1"):
            cmd[-1] = count
            subprocess.run(cmd, cwd=self.work, env=env, check=True)
        self.assertEqual((self.work / "turns").read_text().splitlines(), ["ok"])
        self.assertTrue((self.work / "catalogo-web.sqlite3").is_file())


    def test_runner_loads_own_skill_and_renews_only_after_explicit_closure(self):
        cmd, env = self.runner()
        cmd[-1] = "1"
        def call(argv):
            return subprocess.run(argv, cwd=self.work, env=env, capture_output=True, text=True)

        self.assertEqual(call(cmd + ["--plan", "diciembre"]).returncode, 0)
        self.assertEqual(Path((self.work / "cwd.txt").read_text().strip()), self.work)
        self.assertIn(str(SCRIPTS.parent / "SKILL.md"), (self.work / "args.txt").read_text())
        self.assertEqual(self.action("heredar", "clic").returncode, 0)
        self.assertEqual(self.action("confirmar", "RECIBO-PREVIO").returncode, 0)
        self.assertNotEqual(call(cmd + ["--plan", "enero"]).returncode, 0)
        cmd[-1] = "3"
        self.assertEqual(call(cmd + ["--plan", "diciembre"]).returncode, 0)
        self.assertEqual((self.work / "turns").read_text().splitlines(), ["ok"])
        stop = [sys.executable, SCRIPTS / "ciclo.py", "--cerrar-plan", "--plan"]
        self.assertEqual(call(stop + ["diciembre"]).returncode, 0)
        self.assertEqual(call(cmd + ["--plan", "diciembre"]).returncode, 0)
        self.assertEqual(call(cmd + ["--plan", "enero"]).returncode, 0)
        self.assertEqual((self.work / "turns").read_text().splitlines(), ["ok", "ok"])
        with sqlite3.connect(self.work / "ciclos.sqlite3") as db:
            self.assertEqual(db.execute("SELECT plan FROM turnos ORDER BY inicio").fetchall(),
                             [("diciembre",), ("enero",)])
        self.assertEqual(self.action("ver").stdout.strip(), "confirmado")
        (self.work / "mandato.md").unlink()
        self.assertEqual(call(stop + ["enero"]).returncode, 0)
        self.assertNotEqual(call(cmd + ["--plan", "enero"]).returncode, 0)
        self.assertEqual((self.work / "turns").read_text().splitlines(), ["ok", "ok"])

    def test_old_turns_migrate_to_initial_budget(self):
        cmd, env = self.runner()
        with sqlite3.connect(self.work / "ciclos.sqlite3") as db:
            db.execute("CREATE TABLE turnos (inicio TEXT PRIMARY KEY, resultado TEXT)")
            db.execute("INSERT INTO turnos VALUES (?, '0')", (datetime.now(timezone.utc).isoformat(),))
        cmd[-1] = "1"
        self.assertNotEqual(subprocess.run(cmd + ["--plan", "nuevo"], cwd=self.work, env=env,
                                           capture_output=True).returncode, 0)
        subprocess.run(cmd, cwd=self.work, env=env, check=True)
        self.assertFalse((self.work / "turns").exists())

if __name__ == "__main__":
    unittest.main()

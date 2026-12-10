"""Turnos acotados de Codex en un expediente privado POSIX."""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from urllib.error import URLError

from catalogo import run as read_catalogue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cada-horas", type=float, required=True)
    parser.add_argument("--ciclos", type=int, required=True, help="Máximo total del plan")
    parser.add_argument("--hasta", required=True, help="Fecha ISO con hora y zona")
    parser.add_argument("--una-vez", action="store_true", help="Un turno si ya vence")
    parser.add_argument("--archivo-catalogo", type=Path, help="Usa una copia JSON local en este turno")
    args = parser.parse_args()
    expiry = datetime.fromisoformat(args.hasta)
    if (expiry.utcoffset() is None or not math.isfinite(args.cada_horas)
            or args.cada_horas <= 0 or args.ciclos < 1):
        parser.error("Define un horario con zona, un intervalo y un límite positivos.")
    os.umask(0o077)
    if not Path("mandato.md").is_file():
        parser.error("Abre el expediente privado de la empresa con mandato.md.")
    prompt = ("Usa $tfdfunding. Lee mandato.md y el expediente de esta empresa. "
              "Respeta vigencia, revocación, límites y permisos. Ejecuta un ciclo "
              "dentro del alcance y guarda resultados y próximas acciones en disco. "
              "Comprueba PAUSA y mandato.md antes de cada escritura externa. "
              "Si faltan permisos, documenta el bloqueo. No actives otros horarios.")
    with open(".ciclo.lock", "a") as lock, sqlite3.connect("ciclos.sqlite3") as db:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("Ya hay un ciclo activo para esta empresa.")
        db.execute("""CREATE TABLE IF NOT EXISTS turnos
                   (inicio TEXT PRIMARY KEY, resultado TEXT)""")
        while Path("mandato.md").is_file() and not Path("PAUSA").exists():
            now = datetime.now(timezone.utc)
            count, last = db.execute("SELECT count(*), max(inicio) FROM turnos").fetchone()
            if count >= args.ciclos or now >= expiry:
                return
            if last:
                due = datetime.fromisoformat(last) + timedelta(hours=args.cada_horas)
                if now < due:
                    if args.una_vez:
                        return
                    time.sleep(min(60, (min(due, expiry) - now).total_seconds()))
                    continue
            stamp = now.isoformat()
            db.execute("INSERT INTO turnos VALUES (?, 'iniciado')", (stamp,))
            db.commit()
            try:
                result = read_catalogue("actualizar", args.archivo_catalogo)
                news = (f"Catálogo actualizado con {result['presentes']} vías y {len(result['cambios'])} cambios. "
                        "Consulta catalogo.py ver --cambios y los expedientes relacionados.")
            except (ValueError, OSError, sqlite3.Error, URLError) as error:
                print(f"No se actualizó el catálogo: {error}", file=sys.stderr)
                news = "Falló la actualización. Indica la fecha y origen de la última copia si existe."
            remaining = (expiry - datetime.now(timezone.utc)).total_seconds()
            if remaining <= 0 or Path("PAUSA").exists() or not Path("mandato.md").is_file():
                return
            # Una caída consume su turno. El próximo ciclo reconcilia el expediente.
            run = subprocess.run(["codex", "exec", "--skip-git-repo-check", "--sandbox",
                                  "workspace-write", prompt + " " + news], stdin=subprocess.DEVNULL,
                                 pass_fds=(lock.fileno(),), timeout=min(1800, remaining), check=False)
            db.execute("UPDATE turnos SET resultado=? WHERE inicio=?",
                       (str(run.returncode), stamp))
            db.commit()
            if run.returncode or args.una_vez:
                sys.exit(run.returncode)


if __name__ == "__main__":
    main()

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


def prepare_plan(db, args, expiry):
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS turnos (inicio TEXT PRIMARY KEY, resultado TEXT)")
    if "plan" not in {r[1] for r in db.execute("PRAGMA table_info(turnos)")}:
        db.execute("ALTER TABLE turnos ADD COLUMN plan TEXT NOT NULL DEFAULT 'inicial'")
    db.execute("""CREATE TABLE IF NOT EXISTS planes
               (id TEXT PRIMARY KEY, limite INTEGER, horas REAL, hasta TEXT, cerrado INTEGER NOT NULL)""")
    active = db.execute("SELECT id FROM planes WHERE cerrado=0").fetchone()
    row = db.execute("SELECT limite,horas,hasta,cerrado FROM planes WHERE id=?", (args.plan,)).fetchone()
    if active and active[0] != args.plan:
        sys.exit("Cierra primero el plan vigente: " + active[0])
    legacy = db.execute("""SELECT 1 FROM turnos WHERE plan='inicial'
                        AND NOT EXISTS (SELECT 1 FROM planes WHERE id='inicial') LIMIT 1""").fetchone()
    if legacy and args.plan != "inicial":
        sys.exit("Los turnos anteriores pertenecen al plan inicial. Ciérralo antes de renovar.")
    if args.cerrar_plan:
        if not row and not legacy:
            sys.exit("Plan desconocido.")
        db.execute("INSERT OR IGNORE INTO planes VALUES (?,0,0,'',1)", (args.plan,))
        db.execute("UPDATE planes SET cerrado=1 WHERE id=?", (args.plan,))
        db.commit()
        return None
    if row and row[3]:
        print("Plan cerrado.")
        return None
    if row:
        # Un reinicio puede acortar los permisos, nunca ampliarlos.
        args.ciclos = min(row[0], args.ciclos)
        args.cada_horas = max(row[1], args.cada_horas)
        expiry = min(datetime.fromisoformat(row[2]), expiry)
    db.execute("CREATE TABLE IF NOT EXISTS topes_casos (plan TEXT PRIMARY KEY, maximo INTEGER NOT NULL)")
    cap = db.execute("SELECT maximo FROM topes_casos WHERE plan=?", (args.plan,)).fetchone()
    if cap or row:
        args.casos_por_turno = min(args.casos_por_turno, cap[0] if cap else 1)
    db.execute("INSERT OR REPLACE INTO topes_casos VALUES (?,?)", (args.plan, args.casos_por_turno))
    db.execute("INSERT OR REPLACE INTO planes VALUES (?,?,?,?,0)",
               (args.plan, args.ciclos, args.cada_horas, expiry.isoformat()))
    db.commit()
    return expiry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cada-horas", type=float)
    parser.add_argument("--ciclos", type=int, help="Máximo total del plan")
    parser.add_argument("--hasta", help="Fecha ISO con hora y zona")
    parser.add_argument("--una-vez", action="store_true", help="Un turno si ya vence")
    parser.add_argument("--archivo-catalogo", type=Path, help="Usa una copia JSON local en este turno")
    parser.add_argument("--plan", default="inicial", help="ID estable del período autorizado")
    parser.add_argument("--cerrar-plan", action="store_true", help="Cierra ese período definitivamente")
    parser.add_argument("--casos-por-turno", type=int, default=1,
                        help="Casos secuenciales del agente LangGraph en cada turno (1 a 5)")
    args = parser.parse_args()
    if not 1 <= args.casos_por_turno <= 5:
        parser.error("Elige entre 1 y 5 casos por turno.")
    if not args.plan.strip():
        parser.error("Se necesita un ID de plan.")
    expiry = None
    if not args.cerrar_plan:
        if args.hasta is None or args.ciclos is None or args.cada_horas is None:
            parser.error("Se requieren --hasta, --ciclos y --cada-horas.")
        expiry = datetime.fromisoformat(args.hasta)
        if (expiry.utcoffset() is None or not math.isfinite(args.cada_horas)
                or args.cada_horas <= 0 or args.ciclos < 1):
            parser.error("Define un horario con zona, un intervalo y un límite positivos.")
    os.umask(0o077)
    if not args.cerrar_plan and not Path("mandato.md").is_file():
        parser.error("Abre el expediente privado de la empresa con mandato.md.")
    if args.cerrar_plan and not Path("ciclos.sqlite3").is_file():
        parser.error("No hay historial de ciclos en este expediente.")
    if (not args.cerrar_plan and not Path("empresa.json").exists()
            and (Path("flujo.sqlite3").exists() or Path("perfil.json").exists())):
        parser.error("Restauración incompleta. Recupera empresa.json antes de iniciar un turno.")
    skill = Path(__file__).resolve().parents[1] / "SKILL.md"
    if not args.cerrar_plan and not skill.is_file():
        parser.error("Falta SKILL.md en la instalación de este ejecutor.")
    prompt = (f"Lee y aplica la skill instalada en este archivo exacto: {skill}. "
              "Resuelve sus referencias y scripts desde la carpeta de ese archivo. "
              "Usa el directorio de trabajo actual para mandato.md y el expediente de la empresa. "
              "Respeta vigencia, revocación, límites y permisos. Ejecuta un ciclo "
              "dentro del alcance y guarda resultados y próximas acciones en disco. "
              "Comprueba PAUSA y mandato.md antes de cada escritura externa. "
              "Si faltan permisos, documenta el bloqueo. No actives otros horarios.")
    with open(".ciclo.lock", "a") as lock, sqlite3.connect("ciclos.sqlite3") as db:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("Ya hay un ciclo activo para esta empresa.")
        expiry = prepare_plan(db, args, expiry)
        if expiry is None:
            return
        while Path("mandato.md").is_file() and not Path("PAUSA").exists():
            now = datetime.now(timezone.utc)
            count, last = db.execute("SELECT count(*), max(inicio) FROM turnos WHERE plan=?", (args.plan,)).fetchone()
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
            db.execute("INSERT INTO turnos (inicio,resultado,plan) VALUES (?, 'iniciado', ?)", (stamp, args.plan))
            db.commit()
            if Path("empresa.json").is_file():
                # Los datos privados de la empresa se quedan en el entorno acordado.
                if sys.version_info < (3, 11):
                    sys.exit("El motor LangGraph requiere Python 3.11 o superior.")
                from flujo import tick
                from operador import Operator
                operator = Operator(min(time.time() + 1800, expiry.timestamp()), lock.fileno())
                try:
                    turn = tick(operator, args.casos_por_turno, args.archivo_catalogo)
                    print(f"Turno completado: {len(turn['worked'])} caso(s), {turn['cases']} en el expediente.")
                    code = 0
                except (ValueError, OSError, RuntimeError, KeyError, TypeError, sqlite3.Error,
                        subprocess.SubprocessError) as error:
                    print(f"Turno pendiente: {error}", file=sys.stderr)
                    code = 1
            else:
                print("Modo anterior. Para usar LangGraph inicializa el dominio con flujo.py iniciar.", file=sys.stderr)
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
                code = run.returncode
            db.execute("UPDATE turnos SET resultado=? WHERE inicio=?", (str(code), stamp))
            db.commit()
            if code or args.una_vez:
                sys.exit(code)


if __name__ == "__main__":
    main()

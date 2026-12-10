"""Registro local de intentos. Un expediente privado por entidad."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys


def authorise(db, key, package_file):
    if Path("PAUSA").exists() or not Path("mandato.md").is_file():
        sys.exit("El mandato falta o está en pausa.")
    grant = json.loads(Path("permiso.json").read_text())
    raw = package_file.read_bytes()
    package = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    now = datetime.now(timezone.utc)
    start, end = [datetime.fromisoformat(grant[k]) for k in ("desde", "hasta")]
    if (start.tzinfo is None
            or end.tzinfo is None or not start <= now < end):
        sys.exit("Permiso fuera de vigencia.")
    if (not grant["id"] or not grant["evidencia"] or key != package["clave"]
            or key not in grant["rutas"] or not package["cuenta"]
            or package["cuenta"] != grant["cuenta"] or not package["destino"]
            or package["destino"] not in grant["rutas"][key]):
        sys.exit("El permiso no cubre esta cuenta, convocatoria o destino.")
    special = package.get("acciones_especiales", [])
    allowed = grant.get("acciones_especiales", [])
    if (not isinstance(special, list) or not isinstance(allowed, list)
            or any(not isinstance(item, str) or item not in allowed for item in special)):
        sys.exit("Falta autorización expresa para una acción especial del paquete.")
    if grant["modo"] == "individual":
        if grant["versiones"].get(key) != digest:
            sys.exit("La versión carece de aprobación.")
    elif grant["modo"] != "delegado":
        sys.exit("El modo elegido no permite enviar automáticamente.")
    used = db.execute("""SELECT count(*) FROM eventos e WHERE permiso=?
        AND estado IN ('incierto','confirmado') AND rowid=(
            SELECT max(rowid) FROM eventos WHERE clave=e.clave)""", (grant["id"],)).fetchone()[0]
    if type(grant["max_envios"]) is not int or used >= grant["max_envios"]:
        sys.exit("Se agotó el cupo autorizado.")
    return grant["id"], digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("accion", choices=["reservar", "heredar", "liberar", "confirmar", "ver"])
    parser.add_argument("clave")
    parser.add_argument("referencia", nargs="?")
    parser.add_argument("--paquete", type=Path)
    parser.add_argument("--permiso-previo", help="ID acreditado del mandato del intento heredado")
    args = parser.parse_args()
    if args.accion in ("heredar", "liberar", "confirmar") and not (args.referencia or "").strip():
        parser.error("Falta la referencia privada que justifica la transición.")
    if args.accion == "reservar" and not args.paquete:
        parser.error("Falta --paquete con la versión que se presentará.")
    if args.permiso_previo and args.accion != "heredar":
        parser.error("--permiso-previo solo identifica intentos heredados.")
    os.umask(0o077)
    if not Path("mandato.md").is_file() and not Path("envios.sqlite3").is_file():
        parser.error("Abre el expediente privado de la empresa.")
    with sqlite3.connect("envios.sqlite3", isolation_level=None) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS eventos
                   (clave TEXT, estado TEXT, referencia TEXT, fecha TEXT, permiso TEXT, version TEXT)""")
        columns = {r[1] for r in db.execute("PRAGMA table_info(eventos)")}
        for field in ("permiso", "version"):
            if field not in columns:
                db.execute("ALTER TABLE eventos ADD COLUMN " + field + " TEXT")
        row = db.execute("""SELECT estado,permiso,version FROM eventos
                         WHERE clave=? ORDER BY rowid DESC LIMIT 1""", (args.clave,)).fetchone()
        estado, grant, digest = row or ("libre", None, None)
        if args.accion == "ver":
            print(estado)
            return
        if args.accion in ("reservar", "heredar") and estado == "libre":
            if args.accion == "reservar":
                grant, digest = authorise(db, args.clave, args.paquete)
            else:
                grant, digest = args.permiso_previo, None
            nuevo = "incierto"
        elif args.accion in ("liberar", "confirmar") and estado == "incierto":
            nuevo = "confirmado" if args.accion == "confirmar" else "libre"
        else:
            sys.exit("Transición bloqueada. Estado actual: " + estado)
        db.execute("INSERT INTO eventos VALUES (?,?,?,?,?,?)", (args.clave, nuevo, args.referencia,
                   datetime.now(timezone.utc).isoformat(), grant, digest))
        db.commit()
        print(nuevo)


if __name__ == "__main__":
    main()

"""Integración HTTP sobre un servidor y un fichero SQLite temporales."""
from contextlib import closing
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import bcrypt
from jose import jwt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import simulacion_cine as demo


class SimulacionTest(unittest.TestCase):
    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        archivo = Path(temporal.name) / "cine.db"
        # Una ficha anterior a la migración debe seguir disponible.
        with closing(sqlite3.connect(archivo)) as db, db:
            db.execute("CREATE TABLE peliculas (id VARCHAR PRIMARY KEY, nombre VARCHAR, duracion INTEGER, genero VARCHAR)")
            db.execute("INSERT INTO peliculas VALUES ('antigua', 'Anterior', 80, 'Drama')")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.puerto = sock.getsockname()[1]
        password = secrets.token_urlsafe(16)
        self.secreto = secrets.token_hex(32)
        env = patch.dict(os.environ, {
            "DATABASE_URL": f"sqlite:///{archivo.as_posix()}",
            "ADMIN_EMAIL": demo.ADMIN, "ADMIN_NOMBRE": "Administrador del cine",
            "ADMIN_PASSWORD_HASH": bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
            "JWT_SECRET": self.secreto, "JWT_EXPIRE_MINUTES": "30",
            "CINE_API": f"http://127.0.0.1:{self.puerto}", "CINE_ADMIN_PASSWORD": password,
            "CINE_CLIENTE_PASSWORD": secrets.token_urlsafe(16),
        })
        env.start()
        self.addCleanup(env.stop)
        self.arrancar()

    def arrancar(self):
        self.servidor = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(self.puerto), "--no-access-log"],
            cwd=ROOT / "backend")
        self.addCleanup(self.parar)
        for _ in range(100):
            try:
                demo.api("/")
                return
            except URLError:
                if self.servidor.poll() is not None:
                    self.fail("El servidor terminó durante el arranque")
                time.sleep(0.1)
        self.fail("El servidor no llegó a responder")

    def parar(self):
        self.servidor.terminate()
        self.servidor.wait(timeout=15)

    def rechazo(self, status, *args, **kwargs):
        with self.assertRaises(HTTPError) as error:
            demo.api(*args, **kwargs)
        self.assertEqual(error.exception.code, status)

    def test_simulacion_y_reinicio(self):
        demo.simular()
        admin = demo.login(demo.ADMIN, os.environ["CINE_ADMIN_PASSWORD"])
        cliente = demo.login(demo.CLIENTE, os.environ["CINE_CLIENTE_PASSWORD"])
        self.assertEqual(jwt.decode(cliente, self.secreto, algorithms=["HS256"])["sub"], demo.CLIENTE)
        caducado = jwt.encode(dict(sub=demo.CLIENTE, iss="web-cine", role="usuario", exp=1), self.secreto, algorithm="HS256")
        for token in ("invalido", caducado):
            self.rechazo(401, "/mis-reservas", token=token)
        self.rechazo(409, "/usuarios", dict(nombre="Demo", email=demo.CLIENTE, password=os.environ["CINE_CLIENTE_PASSWORD"]))
        peliculas = demo.api("/peliculas")
        self.assertEqual(len(peliculas), 6)
        self.assertIsNone(demo.api("/peliculas/antigua")["poster_url"])
        ficha = {k: v for k, v in peliculas[-1].items() if k != "id"}
        self.rechazo(403, "/peliculas", ficha, cliente)
        self.rechazo(422, "/peliculas", dict(ficha, trailer_url="https://example.com/"), admin)
        sesiones = demo.api("/sesiones")
        self.assertEqual(len(sesiones), 14)
        self.assertEqual(len({s["fecha"][:10] for s in sesiones}), 7)
        salas = {s["id"]: s["filas"] * s["columnas"] for s in demo.api("/salas")}
        niveles = {round(len(s["butacas_ocupadas"]) / salas[s["sala_id"]], 1) for s in sesiones}
        self.assertEqual(niveles, {0.2, 0.5, 0.8, 0.9, 1})
        s = next(s for s in sesiones if len(s["butacas_ocupadas"]) < salas[s["sala_id"]])
        datos = {k: s[k] for k in ("pelicula_id", "sala_id", "fecha", "precio")}
        self.rechazo(409, "/sesiones", datos, admin)
        self.rechazo(403, "/sesiones", datos, cliente)
        libres = demo.api(f"/sesiones/{s['id']}/butacas")["disponibles"]
        compra = dict(sesion_id=s["id"], butacas=libres[:2], nombre="Invitado", email=demo.CLIENTE)
        invitada = demo.api("/reservas", compra)
        self.assertEqual(invitada["precio_total"], len(compra["butacas"]) * s["precio"])
        self.rechazo(409, "/reservas", compra)
        ruta = "/reservas/" + invitada["id"]
        self.rechazo(403, ruta, token=cliente)
        self.assertEqual(demo.api(ruta, token=invitada["access_token"])["id"], invitada["id"])
        propias = demo.api("/mis-reservas", token=cliente)
        self.assertEqual(len(propias), 14)
        self.assertNotIn(invitada["id"], [r["id"] for r in propias])
        self.rechazo(403, "/reservas/" + propias[0]["id"], token=invitada["access_token"])
        self.assertEqual(demo.api("/reservas/" + propias[0]["id"], token=cliente), propias[0])
        def ocupacion():
            return [{**s, "butacas_ocupadas": sorted(s["butacas_ocupadas"])} for s in demo.api("/sesiones")]

        antes = ocupacion()
        self.parar()
        self.arrancar()
        demo.simular()
        self.assertEqual(ocupacion(), antes)
        self.assertEqual(demo.api("/peliculas"), peliculas)
        self.assertEqual(demo.api("/mis-reservas", token=cliente), propias)
        self.assertEqual(len(demo.api("/usuarios", token=admin)), 2)


if __name__ == "__main__":
    unittest.main()

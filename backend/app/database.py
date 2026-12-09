"""SQLite local, configurable con DATABASE_URL."""

import os
from pathlib import Path

from sqlalchemy import create_engine, event

from app.models import Base, UsuarioDB


def create_database_engine(url: str | None = None):
    default_path = Path(__file__).resolve().parent.parent / "data" / "cine.db"
    url = url or os.getenv("DATABASE_URL") or f"sqlite:///{default_path.as_posix()}"
    if not url.startswith("sqlite:///"):
        raise ValueError("Esta primera versión utiliza SQLite (sqlite:///...).")
    filename = url.removeprefix("sqlite:///")
    if filename != ":memory:":
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _):
        connection.isolation_level = None
        connection.execute("PRAGMA foreign_keys=ON")

    @event.listens_for(engine, "begin")
    def begin_transaction(connection):
        # Serializa la lectura-validación-escritura incluso entre varios procesos.
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def initialize_database(engine, admin_email=None, admin_nombre=None, admin_password_hash=None):
    from sqlalchemy.orm import Session
    from app.crud import load_service, save_service

    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        for tabla, campos in (("peliculas", ("sinopsis", "poster_url", "trailer_url")),
                              ("reservas", ("cuenta_email",))):
            existentes = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({tabla})")}
            for campo in campos:
                if campo not in existentes:
                    referencia = " REFERENCES usuarios(email)" if campo == "cuenta_email" else ""
                    conn.exec_driver_sql(f"ALTER TABLE {tabla} ADD COLUMN {campo} VARCHAR{referencia}")
    with Session(engine) as db, db.begin():
        if admin_email and db.get(UsuarioDB, admin_email) is None:
            db.add(UsuarioDB(email=admin_email, nombre=admin_nombre,
                             hashed_password=admin_password_hash, role="admin"))
        save_service(db, load_service(db))

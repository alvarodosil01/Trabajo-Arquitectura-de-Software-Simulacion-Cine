"""Contratos de entrada y salida (Pydantic 2)."""

import re
from datetime import datetime
from urllib.parse import urlsplit, parse_qs
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True, extra="forbid")


class PeliculaInput(Schema):
    nombre: str = Field(min_length=1, max_length=200)
    duracion: int = Field(gt=0, le=1440, strict=True)
    genero: str = Field(min_length=1, max_length=100)
    sinopsis: str | None = Field(default=None, max_length=2000)
    poster_url: str | None = Field(default=None, max_length=2048)
    trailer_url: str | None = Field(default=None, max_length=2048)

    @field_validator("poster_url", "trailer_url")
    @classmethod
    def enlace_seguro(cls, value, info):
        if value is None:
            return value
        url = urlsplit(str(HttpUrl(value)))
        if (not value.startswith("https://") or url.scheme != "https" or not url.hostname or url.username is not None
                or "\\" in value or any(c.isspace() or ord(c) < 32 for c in value)):
            raise ValueError("Introduce una URL HTTPS válida")
        if info.field_name == "trailer_url":
            video = ""
            if url.netloc.lower() in {"youtube.com", "www.youtube.com", "m.youtube.com"} and url.path == "/watch":
                ids = parse_qs(url.query).get("v", [])
                if len(ids) == 1:
                    video = ids[0]
            elif url.netloc.lower() == "youtu.be":
                video = url.path.removeprefix("/")
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
                raise ValueError("Introduce un enlace a un vídeo de YouTube")
        return url.geturl()


class PeliculaOutput(PeliculaInput):
    id: str


class SalaOutput(Schema):
    id: str
    numero: int
    filas: int
    columnas: int


class SesionInput(Schema):
    pelicula_id: str = Field(min_length=1)
    sala_id: str = Field(min_length=1)
    fecha: datetime
    precio: float = Field(gt=0, allow_inf_nan=False)

    @field_validator("fecha")
    @classmethod
    def fecha_local(cls, value):
        if value.tzinfo is not None:
            raise ValueError("Usa la hora local del cine sin zona: 2027-01-15T18:00:00")
        return value

    @field_validator("precio", mode="before")
    @classmethod
    def precio_valido(cls, value):
        if isinstance(value, bool):
            raise ValueError("El precio debe ser un número")
        return value

    @field_validator("precio")
    @classmethod
    def centimos(cls, value):
        if round(value, 2) != value:
            raise ValueError("El precio admite como máximo dos decimales")
        return value


class SesionOutput(SesionInput):
    id: str
    butacas_ocupadas: list[str]


class ReservaInput(Schema):
    sesion_id: str = Field(min_length=1)
    butacas: list[Annotated[str, Field(min_length=2, max_length=8)]] = Field(min_length=1)
    email: EmailStr
    nombre: str = Field(min_length=1, max_length=200)


class ReservaOutput(Schema):
    id: str
    cliente_id: str
    sesion_id: str
    fecha_reserva: datetime
    precio_total: float
    butacas_reservadas: list[str]


class DisponibilidadOutput(Schema):
    sesion_id: str
    disponibles: list[str]
    ocupadas: list[str]


class Token(Schema):
    access_token: str
    token_type: str = "bearer"


class ReservaCreadaOutput(ReservaOutput):
    access_token: str
    token_type: str = "bearer"


class UsuarioInput(Schema):
    email: EmailStr
    nombre: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=72)


class UsuarioOutput(Schema):
    email: EmailStr
    nombre: str
    role: str

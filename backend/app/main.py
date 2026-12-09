"""Punto de entrada: python -m uvicorn app.main:app --reload."""

from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse
from pydantic import EmailStr
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.database import create_database_engine, initialize_database
from app.dependencies import get_cine_service
from app.schemas import (
    DisponibilidadOutput, PeliculaInput, PeliculaOutput, ReservaInput,
    ReservaOutput, ReservaCreadaOutput, Token, SalaOutput, SesionInput, SesionOutput,
    UsuarioInput, UsuarioOutput,
)
from app.security import (
    configure_security, create_access_token, get_current_admin, get_current_user,
    get_optional_user, get_password_hash, verify_password,
)
from app.models import UsuarioDB
from cine.models.pelicula import Pelicula
from cine.services.cine_service import CineService
from cine.services.errors import ConflictError, NotFoundError


Service = Annotated[CineService, Depends(get_cine_service, scope="function")]


def create_app(database_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_security(app)
        engine = create_database_engine(database_url)
        app.state.engine = engine
        try:
            initialize_database(engine, app.state.admin_email, app.state.admin_nombre, app.state.admin_password_hash)
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="API del cine",
        description="Películas, salas, sesiones y reservas con autenticación JWT.",
        lifespan=lifespan,
    )

    @application.exception_handler(ValueError)
    async def domain_error(request: Request, error: ValueError):
        status = 404 if isinstance(error, NotFoundError) else (
            409 if isinstance(error, ConflictError) else 422
        )
        return JSONResponse(status_code=status, content={"detail": str(error)})

    @application.exception_handler(IntegrityError)
    async def integrity_error(request: Request, error: IntegrityError):
        return JSONResponse(status_code=409, content={"detail": "Conflicto con los datos existentes"})

    @application.exception_handler(OperationalError)
    async def database_error(request: Request, error: OperationalError):
        return JSONResponse(status_code=503, content={"detail": "Base de datos no disponible; vuelve a intentarlo"})

    @application.get("/", tags=["Estado"])
    def root():
        return {"nombre": "API del cine", "docs": "/docs"}

    @application.post("/token", response_model=Token, tags=["Autenticación"])
    def login(request: Request, form: OAuth2PasswordRequestForm = Depends()):
        email = form.username.strip().lower()
        with Session(request.app.state.engine) as db:
            user = db.get(UsuarioDB, email)
            valid = user is not None and verify_password(form.password, user.hashed_password)
            role = user.role if user else None
        if not valid:
            raise HTTPException(401, "Email o contraseña incorrectos", headers={"WWW-Authenticate": "Bearer"})
        return Token(access_token=create_access_token(request, email, role, timedelta(minutes=request.app.state.jwt_expire_minutes)))

    @application.post("/usuarios", response_model=UsuarioOutput, status_code=201, tags=["Usuarios"])
    def registrar_usuario(request: Request, data: UsuarioInput):
        email = str(data.email).lower()
        password = data.password.encode()
        if len(password) > 72:
            raise HTTPException(422, "La contraseña no puede superar 72 bytes")
        with Session(request.app.state.engine) as db, db.begin():
            if db.get(UsuarioDB, email):
                raise HTTPException(409, "El usuario ya existe")
            user = UsuarioDB(email=email, nombre=data.nombre,
                             hashed_password=get_password_hash(data.password), role="usuario")
            db.add(user)
            return UsuarioOutput.model_validate(user)

    @application.get("/usuarios", response_model=list[UsuarioOutput], tags=["Usuarios"])
    def listar_usuarios(request: Request, admin=Depends(get_current_admin)):
        with Session(request.app.state.engine) as db:
            return [UsuarioOutput.model_validate(u) for u in db.query(UsuarioDB).all()]

    @application.get("/usuarios/me", tags=["Autenticación"])
    def cuenta(user=Depends(get_current_user)):
        if user["role"] == "reserva":
            raise HTTPException(403, "Se requiere una cuenta")
        return {"email": user["sub"], "role": user["role"]}

    @application.get("/admin/me", tags=["Autenticación"])
    def admin_me(request: Request, user=Depends(get_current_admin)):
        return {"email": user["sub"], "nombre": request.app.state.admin_nombre, "role": "admin"}


    @application.get("/peliculas", response_model=list[PeliculaOutput], tags=["Películas"])
    def peliculas(service: Service):
        return list(service.peliculas.values())


    @application.post("/peliculas", response_model=PeliculaOutput, status_code=201, tags=["Películas"], dependencies=[Depends(get_current_admin)])
    def crear_pelicula(data: PeliculaInput, service: Service):
        return service.agregar_pelicula(Pelicula(**data.model_dump()))


    @application.get("/peliculas/{pelicula_id}", response_model=PeliculaOutput, tags=["Películas"])
    def pelicula(pelicula_id: str, service: Service):
        return service.obtener("peliculas", pelicula_id)


    @application.put("/peliculas/{pelicula_id}", response_model=PeliculaOutput, tags=["Películas"], dependencies=[Depends(get_current_admin)])
    def actualizar_pelicula(pelicula_id: str, data: PeliculaInput, service: Service):
        return service.actualizar_pelicula(pelicula_id, **data.model_dump(exclude_unset=True))


    @application.delete("/peliculas/{pelicula_id}", status_code=204, tags=["Películas"], dependencies=[Depends(get_current_admin)])
    def eliminar_pelicula(pelicula_id: str, service: Service):
        service.eliminar_pelicula(pelicula_id)
        return Response(status_code=204)


    @application.get("/salas", response_model=list[SalaOutput], tags=["Salas"])
    def salas(service: Service):
        return sorted(service.salas.values(), key=lambda sala: sala.numero)


    @application.get("/salas/{sala_id}", response_model=SalaOutput, tags=["Salas"])
    def sala(sala_id: str, service: Service):
        return service.obtener("salas", sala_id)


    @application.get("/sesiones", response_model=list[SesionOutput], tags=["Sesiones"])
    def sesiones(service: Service, pelicula_id: str | None = None):
        return service.listar_sesiones(pelicula_id)


    @application.post("/sesiones", response_model=SesionOutput, status_code=201, tags=["Sesiones"], dependencies=[Depends(get_current_admin)])
    def crear_sesion(data: SesionInput, service: Service):
        return service.crear_sesion(**data.model_dump())


    @application.get("/sesiones/{sesion_id}", response_model=SesionOutput, tags=["Sesiones"])
    def sesion(sesion_id: str, service: Service):
        return service.obtener("sesiones", sesion_id)


    @application.put("/sesiones/{sesion_id}", response_model=SesionOutput, tags=["Sesiones"], dependencies=[Depends(get_current_admin)])
    def actualizar_sesion(sesion_id: str, data: SesionInput, service: Service):
        return service.actualizar_sesion(sesion_id, **data.model_dump())


    @application.delete("/sesiones/{sesion_id}", status_code=204, tags=["Sesiones"], dependencies=[Depends(get_current_admin)])
    def eliminar_sesion(sesion_id: str, service: Service):
        service.eliminar_sesion(sesion_id)
        return Response(status_code=204)


    @application.get("/sesiones/{sesion_id}/butacas", response_model=DisponibilidadOutput, tags=["Sesiones"])
    def butacas(sesion_id: str, service: Service):
        sesion = service.obtener("sesiones", sesion_id)
        return {"sesion_id": sesion_id, "disponibles": service.butacas_disponibles(sesion_id),
                "ocupadas": sorted(sesion.butacas_ocupadas)}


    @application.post("/reservas", response_model=ReservaCreadaOutput, status_code=201, tags=["Reservas"])
    def crear_reserva(request: Request, data: ReservaInput, user: Annotated[dict | None, Depends(get_optional_user)], service: Service):
        if user and (user["role"] == "reserva" or user["sub"] != str(data.email).lower()):
            raise HTTPException(403, "La compra debe realizarse con tu cuenta")
        reserva = service.crear_reserva(**data.model_dump())
        reserva.cuenta_email = user["sub"] if user else None
        datos = ReservaOutput.model_validate(reserva)
        return ReservaCreadaOutput(**datos.model_dump(), access_token=create_access_token(request, reserva.id, "reserva", timedelta(days=90)))


    @application.get("/reservas", response_model=list[ReservaOutput], tags=["Reservas"], dependencies=[Depends(get_current_admin)])
    def reservas(service: Service, email: Annotated[EmailStr, Query()]):
        return service.listar_reservas_por_email(str(email))


    @application.get("/mis-reservas", response_model=list[ReservaOutput], tags=["Reservas"])
    def mis_reservas(user: Annotated[dict, Depends(get_current_user)], service: Service):
        if user["role"] == "reserva":
            raise HTTPException(403, "Se requiere una cuenta")
        return [r for r in service.reservas.values() if r.cuenta_email == user["sub"]]

    @application.get("/reservas/{reserva_id}", response_model=ReservaOutput, tags=["Reservas"])
    def reserva(reserva_id: str, user: Annotated[dict, Depends(get_current_user)], service: Service):
        if user["role"] == "reserva" and user["sub"] != reserva_id:
            raise HTTPException(403, "No tienes acceso a esta reserva")
        entrada = service.obtener("reservas", reserva_id)
        if user["role"] == "usuario" and entrada.cuenta_email != user["sub"]:
            raise HTTPException(403, "No tienes acceso a esta reserva")
        return entrada

    return application


app = create_app()

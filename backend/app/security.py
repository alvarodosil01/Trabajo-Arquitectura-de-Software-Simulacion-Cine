"""Autenticación JWT para administración y consulta de reservas."""
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.models import UsuarioDB

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    password = plain_password.encode("utf-8")
    if len(password) > 72:
        return False
    return bcrypt.checkpw(password, hashed_password.encode("utf-8"))


def configure_security(app):
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    secret = os.getenv("JWT_SECRET", "")
    email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
    if len(secret) < 32 or not email or not password_hash.startswith("$2"):
        raise RuntimeError("Configura JWT_SECRET, ADMIN_EMAIL y ADMIN_PASSWORD_HASH en backend/.env")
    try:
        bcrypt.checkpw(b"validation", password_hash.encode())
    except ValueError as exc:
        raise RuntimeError("ADMIN_PASSWORD_HASH no es un hash bcrypt válido") from exc
    app.state.jwt_secret = secret
    app.state.admin_email = email
    app.state.admin_nombre = os.getenv("ADMIN_NOMBRE", "Administrador")
    app.state.admin_password_hash = password_hash
    app.state.jwt_expire_minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "30"))
    if app.state.jwt_expire_minutes <= 0:
        raise RuntimeError("JWT_EXPIRE_MINUTES debe ser positivo")


def create_access_token(request: Request, subject: str, role: str, lifetime: timedelta):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": subject, "role": role, "iat": now, "exp": now + lifetime, "iss": "web-cine"},
        request.app.state.jwt_secret,
        algorithm="HS256",
    )


optional_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


def get_optional_user(request: Request, token: str | None = Depends(optional_scheme)):
    if token or "Authorization" in request.headers:
        return get_current_user(request, token or "")
    return None


def get_current_user(request: Request, token: str = Depends(oauth2_scheme)):
    error = HTTPException(401, "Token inválido, ausente o caducado", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, request.app.state.jwt_secret, algorithms=["HS256"], issuer="web-cine",
                             options={"require_exp": True, "require_sub": True, "require_iss": True})
    except JWTError:
        raise error from None
    if payload.get("role") not in {"admin", "usuario", "reserva"} or not payload.get("sub"):
        raise error
    if payload["role"] != "reserva":
        with Session(request.app.state.engine) as db:
            user = db.get(UsuarioDB, payload["sub"])
            if user is None or user.role != payload["role"]:
                raise error
    return payload


def get_current_admin(user=Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Se requieren permisos de administrador")
    return user

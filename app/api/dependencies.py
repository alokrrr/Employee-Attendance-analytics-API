"""FastAPI authentication and authorization dependencies."""

from collections.abc import Iterable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.security import decode_access_token
from app.repositories.user_repository import UserRepository

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_model_registry():
    from app import main

    return main.model_registry


def get_db():
    """Return the active application database."""
    from app.database.mongodb import get_database

    return get_database()


def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    db = get_db()
    username = payload.get("sub")
    user = UserRepository(db).find_active_by_username(username) if username else None
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="user not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "username": user["username"],
        "role": user["role"],
        "emp_code": user.get("emp_code"),
        "departments": user.get("departments", []),
    }


def require_roles(*roles: str):
    allowed: Iterable[str] = roles

    def guard(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="insufficient permissions"
            )
        return user

    return guard

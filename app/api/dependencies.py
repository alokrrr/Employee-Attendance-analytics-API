"""FastAPI authentication and authorization dependencies."""

from typing import Iterable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_db():
    """Return the active application database, including test replacements."""
    from app import main

    return main.db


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
    user = (
        db.users.find_one({"username": username, "active": True}) if username else None
    )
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
        "password_hash": user.get("password_hash"),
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

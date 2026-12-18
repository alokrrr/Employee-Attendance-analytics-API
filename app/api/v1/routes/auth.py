"""JWT authentication routes."""

import os

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.core.security import create_access_token, verify_password
from app.repositories.user_repository import UserRepository
from app.schemas.auth import AuthenticatedUser, LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, database: Database = Depends(get_db)) -> TokenResponse:
    user = UserRepository(database).find_by_username(body.username)
    if not user or user.get("active", True) is False:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid username or password",
        )
    if not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid username or password",
        )

    expires_in = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    token = create_access_token(
        subject=user["username"],
        role=user["role"],
        emp_code=user.get("emp_code"),
        departments=user.get("departments", []),
        expires_minutes=expires_in,
    )
    return TokenResponse(access_token=token, expires_in=expires_in * 60)


@router.get("/me", response_model=AuthenticatedUser)
def me(user: dict = Depends(get_current_user)) -> AuthenticatedUser:
    return AuthenticatedUser(
        username=user["username"],
        role=user["role"],
        emp_code=user.get("emp_code"),
        departments=user.get("departments", []),
    )

"""Authentication request and response schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthenticatedUser(BaseModel):
    username: str
    role: Literal["EMPLOYEE", "MANAGER", "ADMIN", "HR"]
    emp_code: str | None = None
    departments: list[str] = Field(default_factory=list)

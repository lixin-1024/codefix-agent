from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel, EmailStr, Field

from app.users import create_user

app = FastAPI(title="Buggy User API")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class UserResponse(BaseModel):
    id: str
    email: EmailStr


@app.post("/register", status_code=201)
def register_user(payload: RegisterRequest) -> UserResponse:
    user = create_user(payload.email, payload.password)
    return UserResponse(**user)

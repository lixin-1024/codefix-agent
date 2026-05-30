from __future__ import annotations

from uuid import uuid4

_USERS: dict[str, dict[str, str]] = {}


def reset_users() -> None:
    _USERS.clear()


def create_user(email: str, password: str) -> dict[str, str]:
    normalized_email = email.strip().lower()
    if normalized_email in _USERS:
        raise ValueError("email already exists")

    user = {
        "id": str(uuid4()),
        "email": normalized_email,
    }
    _USERS[normalized_email] = {**user, "password": password}
    return user

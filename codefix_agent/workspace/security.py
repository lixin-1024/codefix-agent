from __future__ import annotations

import fnmatch
from pathlib import Path


class SecurityError(ValueError):
    """Raised when a tool tries to access a path or command outside its policy."""


IGNORED_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
}

SENSITIVE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "credentials",
    "credentials.json",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "known_hosts",
}

SENSITIVE_PATTERNS = [
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*credential*",
    "*secret*",
    "*token*",
]

SENSITIVE_DIRS = {".ssh", ".aws", ".gcloud", ".azure"}


def is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def resolve_workspace_path(workspace_root: Path, user_path: str | Path, must_exist: bool = False) -> Path:
    root = workspace_root.expanduser().resolve()
    raw = Path(user_path)
    candidate = raw.expanduser() if raw.is_absolute() else root / raw

    if must_exist:
        resolved = candidate.resolve()
    else:
        resolved = candidate.parent.resolve() / candidate.name

    if not is_relative_to(resolved, root):
        raise SecurityError(f"Path escapes workspace: {user_path}")
    return resolved


def is_ignored_dir(path: Path) -> bool:
    return path.name in IGNORED_DIRS


def is_sensitive_path(path: Path) -> bool:
    parts = [part.lower() for part in path.parts]
    if any(part in SENSITIVE_DIRS for part in parts):
        return True
    name = path.name.lower()
    if name in SENSITIVE_NAMES:
        return True
    return any(fnmatch.fnmatch(name, pattern) for pattern in SENSITIVE_PATTERNS)


def is_binary_file(path: Path, sample_size: int = 4096) -> bool:
    try:
        with path.open("rb") as file:
            chunk = file.read(sample_size)
        return b"\0" in chunk
    except OSError:
        return True

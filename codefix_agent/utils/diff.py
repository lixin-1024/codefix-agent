from __future__ import annotations

import re


SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)[^\s'\"]+"),
    re.compile(r"(?i)(token\s*[:=]\s*)[^\s'\"]+"),
    re.compile(r"(?i)(secret\s*[:=]\s*)[^\s'\"]+"),
    re.compile(r"(?i)(password\s*[:=]\s*)[^\s'\"]+"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
]


def redact_secrets(text: str) -> str:
    redacted = text
    for pattern in SECRET_PATTERNS:
        if pattern.pattern.startswith("sk-"):
            redacted = pattern.sub("sk-***REDACTED***", redacted)
        else:
            redacted = pattern.sub(r"\1***REDACTED***", redacted)
    return redacted

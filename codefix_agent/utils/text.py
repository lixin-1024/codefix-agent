from __future__ import annotations

import re
from collections.abc import Iterable


def truncate_text(text: str, max_chars: int = 12_000) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n... [truncated {len(text) - max_chars} chars]"


def numbered_lines(lines: Iterable[str], start_line: int = 1) -> str:
    return "\n".join(f"{idx:>4}: {line.rstrip()}" for idx, line in enumerate(lines, start_line))


def extract_keywords(text: str) -> list[str]:
    tokens = [token.lower() for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text)]
    zh_hints = {
        "邮箱": "email",
        "邮件": "email",
        "注册": "register",
        "用户": "user",
        "重复": "duplicate",
        "测试": "test",
        "失败": "fail",
        "接口": "api",
    }
    for zh, en in zh_hints.items():
        if zh in text:
            tokens.append(en)
    deduped: list[str] = []
    for token in tokens:
        if token not in deduped:
            deduped.append(token)
    return deduped[:8]

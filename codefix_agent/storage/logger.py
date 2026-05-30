from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ToolCallRecord(BaseModel):
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    tool_name: str
    args: dict[str, Any]
    result_summary: str
    success: bool
    duration_ms: int
    error: str | None = None


class ToolLogger:
    def __init__(self, task_dir: Path) -> None:
        self.task_dir = task_dir
        self.task_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.task_dir / "tool_calls.jsonl"

    def record(
        self,
        tool_name: str,
        args: dict[str, Any],
        result_summary: str,
        success: bool,
        started_at: float,
        error: str | None = None,
    ) -> ToolCallRecord:
        record = ToolCallRecord(
            tool_name=tool_name,
            args=args,
            result_summary=result_summary[:1000],
            success=success,
            duration_ms=int((time.perf_counter() - started_at) * 1000),
            error=error,
        )
        with self.log_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n")
        return record

    def read_all(self) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        records: list[dict[str, Any]] = []
        with self.log_path.open("r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    records.append(json.loads(line))
        return records

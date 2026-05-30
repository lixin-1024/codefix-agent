from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from codefix_agent.storage.logger import ToolLogger


class ToolResult(BaseModel):
    tool_name: str
    success: bool
    output: str = ""
    error: str | None = None
    need_approval: bool = False
    data: dict[str, Any] = Field(default_factory=dict)


class ToolContext(BaseModel):
    workspace_path: str
    task_id: str = "manual"
    approved: bool = False
    task_dir: str | None = None

    @property
    def workspace(self) -> Path:
        return Path(self.workspace_path).resolve()


class BaseTool:
    def __init__(self, context: ToolContext, logger: ToolLogger | None = None) -> None:
        self.context = context
        self.logger = logger

    def _log(
        self,
        tool_name: str,
        args: dict[str, Any],
        result: ToolResult,
        started_at: float,
    ) -> ToolResult:
        if self.logger:
            self.logger.record(
                tool_name=tool_name,
                args=args,
                result_summary=result.output or result.error or "",
                success=result.success,
                started_at=started_at,
                error=result.error,
            )
        return result

    def _started(self) -> float:
        return time.perf_counter()

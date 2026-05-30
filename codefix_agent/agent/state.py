from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from codefix_agent.llm.schemas import EditOperation, PlanOutput


TaskStatus = Literal["created", "planning", "waiting_approval", "running", "completed", "failed", "rejected"]


class CodeAgentState(BaseModel):
    task_id: str = ""
    repo_path: str
    workspace_path: str = ""
    user_request: str
    current_stage: str = "created"
    status: TaskStatus = "created"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    repo_summary: str = ""
    relevant_files: list[str] = Field(default_factory=list)
    file_context: dict[str, str] = Field(default_factory=dict)
    plan: PlanOutput | None = None
    approved: bool = False
    approval_action: Literal["approve", "reject", "revise"] | None = None
    approval_feedback: str | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    pending_operations: list[EditOperation] = Field(default_factory=list)
    modified_files: list[str] = Field(default_factory=list)
    test_command: str | None = None
    test_result: dict[str, Any] | None = None
    error_messages: list[str] = Field(default_factory=list)
    retry_count: int = 0
    max_retries: int = 2
    final_diff: str = ""
    final_answer: str = ""
    commit_message: str = ""
    pr_description: str = ""
    workspace_strategy: str | None = None
    patch_file_path: str | None = None
    report_path: str | None = None

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc).isoformat()

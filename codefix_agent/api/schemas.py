from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TaskCreateRequest(BaseModel):
    repo_path: str
    user_request: str
    test_command: str | None = None
    max_retries: int = Field(default=2, ge=0, le=5)


class TaskCreateResponse(BaseModel):
    task_id: str
    status: str
    message: str


class ApprovalRequest(BaseModel):
    action: Literal["approve", "reject", "revise"]
    feedback: str | None = None


class TaskStateResponse(BaseModel):
    task_id: str
    status: str
    current_stage: str
    repo_path: str
    workspace_path: str
    user_request: str
    repo_summary: str
    relevant_files: list[str]
    plan: dict | None
    approved: bool
    modified_files: list[str]
    test_result: dict | None
    retry_count: int
    max_retries: int
    final_answer: str
    commit_message: str
    pr_description: str
    patch_file_path: str | None
    report_path: str | None

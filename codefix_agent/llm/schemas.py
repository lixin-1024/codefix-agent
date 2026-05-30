from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PlanOutput(BaseModel):
    problem_understanding: str
    files_to_inspect: list[str] = Field(default_factory=list)
    files_to_modify: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    test_strategy: str = "Run pytest"
    risks: list[str] = Field(default_factory=list)
    test_command: str | None = None


class EditOperation(BaseModel):
    tool_name: Literal["edit_file", "write_file"]
    path: str
    old_text: str | None = None
    new_text: str | None = None
    content: str | None = None
    reason: str | None = None


class EditDecision(BaseModel):
    rationale: str
    operations: list[EditOperation] = Field(default_factory=list)
    follow_up_commands: list[str] = Field(default_factory=list)


class DebugAnalysis(BaseModel):
    failure_summary: str
    suspected_cause: str
    operations: list[EditOperation] = Field(default_factory=list)
    should_retry: bool = True


class ReportOutput(BaseModel):
    summary: str
    modified_files: list[str] = Field(default_factory=list)
    test_status: str = "unknown"
    risks: list[str] = Field(default_factory=list)
    commit_message: str
    pr_description: str

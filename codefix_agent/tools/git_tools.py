from __future__ import annotations

import subprocess
from pathlib import Path

from codefix_agent.tools.base import BaseTool, ToolContext, ToolResult
from codefix_agent.utils.diff import redact_secrets
from codefix_agent.utils.text import truncate_text


class GitTools(BaseTool):
    def git_status(self) -> ToolResult:
        started = self._started()
        args: dict[str, str] = {}
        try:
            completed = self._git(["status", "--short"])
            files = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
            return self._log(
                "git_status",
                args,
                ToolResult(tool_name="git_status", success=completed.returncode == 0, output=completed.stdout, data={"files": files}),
                started,
            )
        except Exception as exc:
            return self._log("git_status", args, ToolResult(tool_name="git_status", success=False, error=str(exc)), started)

    def git_diff(self, max_chars: int = 20_000) -> ToolResult:
        started = self._started()
        args = {"max_chars": max_chars}
        try:
            completed = self._git(["diff", "--no-ext-diff"])
            full_diff = redact_secrets(completed.stdout)
            full_path = self._write_task_artifact("final.diff", full_diff)
            output = truncate_text(full_diff, max_chars)
            return self._log(
                "git_diff",
                args,
                ToolResult(
                    tool_name="git_diff",
                    success=completed.returncode == 0,
                    output=output,
                    data={"full_diff_path": str(full_path) if full_path else None, "truncated": len(full_diff) > max_chars},
                ),
                started,
            )
        except Exception as exc:
            return self._log("git_diff", args, ToolResult(tool_name="git_diff", success=False, error=str(exc)), started)

    def generate_patch_file(self) -> ToolResult:
        started = self._started()
        args: dict[str, str] = {}
        try:
            diff = self.git_diff(max_chars=10_000_000)
            patch_path = self._write_task_artifact("final.patch", diff.output)
            return self._log(
                "generate_patch_file",
                args,
                ToolResult(
                    tool_name="generate_patch_file",
                    success=True,
                    output=str(patch_path),
                    data={"patch_path": str(patch_path) if patch_path else None},
                ),
                started,
            )
        except Exception as exc:
            return self._log("generate_patch_file", args, ToolResult(tool_name="generate_patch_file", success=False, error=str(exc)), started)

    def _git(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=self.context.workspace,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def _write_task_artifact(self, name: str, content: str) -> Path | None:
        if not self.context.task_dir:
            return None
        task_dir = Path(self.context.task_dir)
        task_dir.mkdir(parents=True, exist_ok=True)
        path = task_dir / name
        path.write_text(content, encoding="utf-8")
        return path


def git_status(context: ToolContext) -> ToolResult:
    return GitTools(context).git_status()


def git_diff(context: ToolContext, max_chars: int = 20_000) -> ToolResult:
    return GitTools(context).git_diff(max_chars)


def generate_patch_file(context: ToolContext) -> ToolResult:
    return GitTools(context).generate_patch_file()

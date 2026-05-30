from __future__ import annotations

import difflib
import shutil
import time
from pathlib import Path

from codefix_agent.tools.base import BaseTool, ToolContext, ToolResult
from codefix_agent.workspace.security import (
    IGNORED_DIRS,
    SecurityError,
    is_binary_file,
    is_ignored_dir,
    is_sensitive_path,
    resolve_workspace_path,
)
from codefix_agent.utils.text import numbered_lines, truncate_text


class FileTools(BaseTool):
    max_read_lines = 240
    max_file_bytes = 1_000_000

    def list_dir(self, path: str = ".") -> ToolResult:
        started = self._started()
        args = {"path": path}
        try:
            target = resolve_workspace_path(self.context.workspace, path, must_exist=True)
            if not target.is_dir():
                raise ValueError(f"Not a directory: {path}")
            entries: list[str] = []
            for child in sorted(target.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
                if child.is_dir() and is_ignored_dir(child):
                    continue
                if is_sensitive_path(child):
                    continue
                suffix = "/" if child.is_dir() else ""
                entries.append(f"{child.name}{suffix}")
            return self._log("list_dir", args, ToolResult(tool_name="list_dir", success=True, output="\n".join(entries), data={"entries": entries}), started)
        except Exception as exc:
            return self._log("list_dir", args, ToolResult(tool_name="list_dir", success=False, error=str(exc)), started)

    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> ToolResult:
        started = self._started()
        args = {"path": path, "start_line": start_line, "end_line": end_line}
        try:
            target = resolve_workspace_path(self.context.workspace, path, must_exist=True)
            self._assert_readable_file(target)
            if start_line < 1:
                raise ValueError("start_line must be >= 1")
            all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            last_line = end_line or min(len(all_lines), start_line + self.max_read_lines - 1)
            if last_line < start_line:
                raise ValueError("end_line must be >= start_line")
            if last_line - start_line + 1 > self.max_read_lines:
                last_line = start_line + self.max_read_lines - 1
            selected = all_lines[start_line - 1 : last_line]
            output = numbered_lines(selected, start_line=start_line)
            return self._log(
                "read_file",
                args,
                ToolResult(
                    tool_name="read_file",
                    success=True,
                    output=output,
                    data={"path": path, "start_line": start_line, "end_line": last_line},
                ),
                started,
            )
        except Exception as exc:
            return self._log("read_file", args, ToolResult(tool_name="read_file", success=False, error=str(exc)), started)

    def write_file(self, path: str, content: str) -> ToolResult:
        started = self._started()
        args = {"path": path, "content_chars": len(content)}
        try:
            self._assert_approved()
            target = resolve_workspace_path(self.context.workspace, path, must_exist=False)
            if is_sensitive_path(target):
                raise SecurityError(f"Refusing to write sensitive path: {path}")
            old_content = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
            self._backup_file(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            diff = self._unified_diff(path, old_content, content)
            return self._log(
                "write_file",
                args,
                ToolResult(
                    tool_name="write_file",
                    success=True,
                    output=truncate_text(diff, 8000),
                    data={"path": path, "diff": diff},
                ),
                started,
            )
        except Exception as exc:
            return self._log("write_file", args, ToolResult(tool_name="write_file", success=False, error=str(exc)), started)

    def edit_file(self, path: str, old_text: str, new_text: str) -> ToolResult:
        started = self._started()
        args = {"path": path, "old_text_chars": len(old_text), "new_text_chars": len(new_text)}
        try:
            self._assert_approved()
            if not old_text:
                raise ValueError("old_text must not be empty")
            target = resolve_workspace_path(self.context.workspace, path, must_exist=True)
            self._assert_readable_file(target)
            content = target.read_text(encoding="utf-8", errors="replace")
            count = content.count(old_text)
            if count == 0:
                raise ValueError(f"old_text not found in {path}")
            if count > 1:
                raise ValueError(f"old_text matched {count} locations in {path}; provide more precise context")
            updated = content.replace(old_text, new_text, 1)
            self._backup_file(target)
            target.write_text(updated, encoding="utf-8")
            diff = self._unified_diff(path, content, updated)
            return self._log(
                "edit_file",
                args,
                ToolResult(
                    tool_name="edit_file",
                    success=True,
                    output=truncate_text(diff, 8000),
                    data={"path": path, "diff": diff},
                ),
                started,
            )
        except Exception as exc:
            return self._log("edit_file", args, ToolResult(tool_name="edit_file", success=False, error=str(exc)), started)

    def _assert_readable_file(self, target: Path) -> None:
        if not target.is_file():
            raise ValueError(f"Not a file: {target.name}")
        if is_sensitive_path(target):
            raise SecurityError(f"Refusing to read sensitive path: {target.name}")
        if target.stat().st_size > self.max_file_bytes:
            raise SecurityError(f"Refusing to read large file > {self.max_file_bytes} bytes")
        if is_binary_file(target):
            raise SecurityError("Refusing to read binary file")

    def _assert_approved(self) -> None:
        if not self.context.approved:
            raise SecurityError("Write/edit operations require approved plan")

    def _backup_file(self, target: Path) -> None:
        if not target.exists():
            return
        task_dir = Path(self.context.task_dir) if self.context.task_dir else self.context.workspace / ".codefix_backups"
        rel = target.resolve().relative_to(self.context.workspace)
        backup = task_dir / "backups" / rel
        backup = backup.with_suffix(backup.suffix + f".{int(time.time() * 1000)}.bak")
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backup)

    def _unified_diff(self, path: str, before: str, after: str) -> str:
        return "".join(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"a/{path}",
                tofile=f"b/{path}",
            )
        )


def list_dir(context: ToolContext, path: str = ".") -> ToolResult:
    return FileTools(context).list_dir(path)


def read_file(context: ToolContext, path: str, start_line: int = 1, end_line: int | None = None) -> ToolResult:
    return FileTools(context).read_file(path, start_line, end_line)


def write_file(context: ToolContext, path: str, content: str) -> ToolResult:
    return FileTools(context).write_file(path, content)


def edit_file(context: ToolContext, path: str, old_text: str, new_text: str) -> ToolResult:
    return FileTools(context).edit_file(path, old_text, new_text)

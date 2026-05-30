from __future__ import annotations

import fnmatch
from pathlib import Path

from codefix_agent.tools.base import BaseTool, ToolContext, ToolResult
from codefix_agent.workspace.security import (
    IGNORED_DIRS,
    SecurityError,
    is_binary_file,
    is_sensitive_path,
)


class SearchTools(BaseTool):
    max_results = 50
    max_file_bytes = 1_000_000

    def grep_search(self, query: str, include_glob: str | None = None) -> ToolResult:
        started = self._started()
        args = {"query": query, "include_glob": include_glob}
        try:
            if not query.strip():
                raise ValueError("query must not be empty")
            results: list[dict[str, str | int]] = []
            lowered = query.lower()
            for file_path in self._iter_files(include_glob):
                try:
                    lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
                except UnicodeDecodeError:
                    continue
                for idx, line in enumerate(lines, start=1):
                    if lowered in line.lower():
                        start = max(1, idx - 2)
                        end = min(len(lines), idx + 2)
                        context = "\n".join(f"{line_no}: {lines[line_no - 1]}" for line_no in range(start, end + 1))
                        rel = file_path.relative_to(self.context.workspace).as_posix()
                        results.append({"path": rel, "line": idx, "context": context})
                        if len(results) >= self.max_results:
                            break
                if len(results) >= self.max_results:
                    break
            output = "\n\n".join(f"{item['path']}:{item['line']}\n{item['context']}" for item in results)
            return self._log(
                "grep_search",
                args,
                ToolResult(
                    tool_name="grep_search",
                    success=True,
                    output=output,
                    data={"results": results},
                ),
                started,
            )
        except Exception as exc:
            return self._log("grep_search", args, ToolResult(tool_name="grep_search", success=False, error=str(exc)), started)

    def _iter_files(self, include_glob: str | None) -> list[Path]:
        files: list[Path] = []
        for path in self.context.workspace.rglob("*"):
            if any(part in IGNORED_DIRS for part in path.parts):
                continue
            if path.is_dir():
                continue
            if include_glob and not fnmatch.fnmatch(path.name, include_glob) and not fnmatch.fnmatch(path.as_posix(), include_glob):
                continue
            if is_sensitive_path(path):
                continue
            if path.stat().st_size > self.max_file_bytes:
                continue
            if is_binary_file(path):
                continue
            files.append(path)
        return files


def grep_search(context: ToolContext, query: str, include_glob: str | None = None) -> ToolResult:
    return SearchTools(context).grep_search(query, include_glob)

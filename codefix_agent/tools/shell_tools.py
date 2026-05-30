from __future__ import annotations

import re
import os
import subprocess
import time

from codefix_agent.config import get_settings
from codefix_agent.tools.base import BaseTool, ToolContext, ToolResult
from codefix_agent.utils.text import truncate_text


SAFE_PREFIXES = (
    "pytest",
    "python -m pytest",
    "python",
    "pip show",
    "pip list",
    "ls",
    "dir",
    "cat",
    "grep",
    "find",
    "git status",
    "git diff",
)

DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\b",
    r"\bsudo\b",
    r"curl\b.*\|\s*(sh|bash|python)",
    r"wget\b.*\|\s*(sh|bash|python)",
    r"\bchmod\s+-R\b",
    r"\bchown\b",
    r"\bmkfs\b",
    r"(^|\s)dd(\s|$)",
    r"\bshutdown\b",
    r"\breboot\b",
    r"~[/\\]\.ssh",
    r"\.ssh[/\\]",
    r"(^|\s)\.env(\s|$)",
    r"credentials?",
    r"secret",
    r"token",
]


class ShellTools(BaseTool):
    def run_shell(self, command: str, timeout: int | None = None) -> ToolResult:
        started = self._started()
        timeout = timeout or get_settings().shell_timeout
        args = {"command": command, "timeout": timeout}
        try:
            safety = self._check_command(command)
            if safety:
                return self._log(
                    "run_shell",
                    args,
                    ToolResult(tool_name="run_shell", success=False, error=safety, need_approval="not in whitelist" in safety),
                    started,
                )
            run_started = time.perf_counter()
            env = os.environ.copy()
            workspace_pythonpath = str(self.context.workspace)
            env["PYTHONPATH"] = (
                workspace_pythonpath
                if not env.get("PYTHONPATH")
                else workspace_pythonpath + os.pathsep + env["PYTHONPATH"]
            )
            completed = subprocess.run(
                command,
                cwd=self.context.workspace,
                capture_output=True,
                text=True,
                shell=True,
                timeout=timeout,
                env=env,
            )
            duration = time.perf_counter() - run_started
            output = (
                f"exit_code={completed.returncode}, duration={duration:.2f}s\n"
                f"--- stdout ---\n{completed.stdout}\n--- stderr ---\n{completed.stderr}"
            )
            return self._log(
                "run_shell",
                args,
                ToolResult(
                    tool_name="run_shell",
                    success=completed.returncode == 0,
                    output=truncate_text(output, 12_000),
                    data={
                        "stdout": completed.stdout,
                        "stderr": completed.stderr,
                        "exit_code": completed.returncode,
                        "duration": duration,
                    },
                ),
                started,
            )
        except subprocess.TimeoutExpired as exc:
            return self._log("run_shell", args, ToolResult(tool_name="run_shell", success=False, error=f"Command timed out after {timeout}s: {exc}"), started)
        except Exception as exc:
            return self._log("run_shell", args, ToolResult(tool_name="run_shell", success=False, error=str(exc)), started)

    def run_tests(self, test_command: str | None = None) -> ToolResult:
        started = self._started()
        command = test_command or "pytest"
        result = self.run_shell(command, timeout=max(get_settings().shell_timeout, 120))
        result.tool_name = "run_tests"
        if result.data:
            result.data["passed"] = result.success
            result.data["summary"] = self._summarize_test_output(result.data.get("stdout", ""), result.data.get("stderr", ""))
        if self.logger:
            self.logger.record(
                tool_name="run_tests",
                args={"test_command": command},
                result_summary=result.output or result.error or "",
                success=result.success,
                started_at=started,
                error=result.error,
            )
        return result

    def _check_command(self, command: str) -> str | None:
        normalized = " ".join(command.strip().split())
        if not normalized:
            return "empty command"
        lowered = normalized.lower()
        for pattern in DANGEROUS_PATTERNS:
            if re.search(pattern, lowered):
                return f"dangerous command rejected by policy: {pattern}"
        if not any(lowered == prefix or lowered.startswith(prefix + " ") for prefix in SAFE_PREFIXES):
            return f"command not in whitelist and needs human approval: {command}"
        return None

    def _summarize_test_output(self, stdout: str, stderr: str) -> str:
        combined = (stdout + "\n" + stderr).strip()
        lines = combined.splitlines()
        interesting = [
            line
            for line in lines
            if "FAILED" in line or "ERROR" in line or "passed" in line or "failed" in line or "Traceback" in line
        ]
        return "\n".join(interesting[-30:]) or combined[-2000:]


def run_shell(context: ToolContext, command: str, timeout: int = 60) -> ToolResult:
    return ShellTools(context).run_shell(command, timeout)


def run_tests(context: ToolContext, test_command: str | None = None) -> ToolResult:
    return ShellTools(context).run_tests(test_command)

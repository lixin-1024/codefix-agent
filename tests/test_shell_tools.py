from __future__ import annotations

from pathlib import Path

from codefix_agent.tools.base import ToolContext
from codefix_agent.tools.shell_tools import ShellTools


def test_run_shell_rejects_dangerous_command(workspace: Path) -> None:
    tools = ShellTools(ToolContext(workspace_path=str(workspace)))

    result = tools.run_shell("rm -rf .")

    assert not result.success
    assert "dangerous" in (result.error or "")


def test_run_shell_executes_safe_command(workspace: Path) -> None:
    tools = ShellTools(ToolContext(workspace_path=str(workspace)))

    result = tools.run_shell("python -c \"print('ok')\"")

    assert result.success
    assert "ok" in result.output

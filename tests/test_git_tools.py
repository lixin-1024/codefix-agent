from __future__ import annotations

from pathlib import Path

from codefix_agent.tools.base import ToolContext
from codefix_agent.tools.git_tools import GitTools


def test_git_diff_returns_modification(git_repo: Path) -> None:
    (git_repo / "hello.py").write_text("print('bye')\n", encoding="utf-8")
    tools = GitTools(ToolContext(workspace_path=str(git_repo)))

    result = tools.git_diff()

    assert result.success
    assert "-print('hello')" in result.output
    assert "+print('bye')" in result.output

from __future__ import annotations

from pathlib import Path

import pytest

from codefix_agent.tools.base import ToolContext
from codefix_agent.tools.file_tools import FileTools
from codefix_agent.workspace.security import SecurityError, resolve_workspace_path


def test_workspace_path_allows_inside_path(workspace: Path) -> None:
    resolved = resolve_workspace_path(workspace, "app/main.py", must_exist=True)
    assert resolved == workspace / "app" / "main.py"


def test_workspace_path_blocks_traversal(workspace: Path) -> None:
    with pytest.raises(SecurityError):
        resolve_workspace_path(workspace, "../../.ssh/id_rsa")


def test_sensitive_file_rejected(workspace: Path) -> None:
    (workspace / ".env").write_text("TOKEN=secret\n", encoding="utf-8")
    tools = FileTools(ToolContext(workspace_path=str(workspace), approved=False))

    result = tools.read_file(".env")

    assert not result.success
    assert "sensitive" in (result.error or "").lower()

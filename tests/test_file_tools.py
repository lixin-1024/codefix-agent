from __future__ import annotations

from pathlib import Path

from codefix_agent.tools.base import ToolContext
from codefix_agent.tools.file_tools import FileTools


def test_list_dir_ignores_noise_dirs(workspace: Path) -> None:
    tools = FileTools(ToolContext(workspace_path=str(workspace)))

    result = tools.list_dir(".")

    assert result.success
    assert ".git" not in result.output
    assert ".venv" not in result.output
    assert "__pycache__" not in result.output
    assert "app/" in result.output


def test_read_file_returns_line_numbers(workspace: Path) -> None:
    target = workspace / "sample.py"
    target.write_text("a\nb\nc\n", encoding="utf-8")
    tools = FileTools(ToolContext(workspace_path=str(workspace)))

    result = tools.read_file("sample.py", start_line=2, end_line=3)

    assert result.success
    assert "   2: b" in result.output
    assert "   3: c" in result.output


def test_edit_file_single_replacement_success(workspace: Path) -> None:
    target = workspace / "sample.py"
    target.write_text("value = 1\n", encoding="utf-8")
    tools = FileTools(ToolContext(workspace_path=str(workspace), approved=True))

    result = tools.edit_file("sample.py", "value = 1\n", "value = 2\n")

    assert result.success
    assert target.read_text(encoding="utf-8") == "value = 2\n"


def test_edit_file_multiple_matches_rejected(workspace: Path) -> None:
    target = workspace / "sample.py"
    target.write_text("x = 1\nx = 1\n", encoding="utf-8")
    tools = FileTools(ToolContext(workspace_path=str(workspace), approved=True))

    result = tools.edit_file("sample.py", "x = 1\n", "x = 2\n")

    assert not result.success
    assert "matched 2" in (result.error or "")

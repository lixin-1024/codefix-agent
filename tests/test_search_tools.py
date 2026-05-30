from __future__ import annotations

from pathlib import Path

from codefix_agent.tools.base import ToolContext
from codefix_agent.tools.search_tools import SearchTools


def test_grep_search_returns_line_and_context(workspace: Path) -> None:
    (workspace / "app" / "users.py").write_text(
        "def register(email):\n    return email\n",
        encoding="utf-8",
    )
    tools = SearchTools(ToolContext(workspace_path=str(workspace)))

    result = tools.grep_search("register", include_glob="*.py")

    assert result.success
    assert result.data["results"][0]["path"] == "app/users.py"
    assert result.data["results"][0]["line"] == 1
    assert "register" in result.output

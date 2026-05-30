from __future__ import annotations

from pathlib import Path

from codefix_agent.agent.state import CodeAgentState
from codefix_agent.storage.task_store import TaskStore


def test_task_store_saves_and_loads_state(tmp_path: Path) -> None:
    store = TaskStore(home=tmp_path)
    state = CodeAgentState(task_id="abc123", repo_path="/repo", user_request="fix bug")

    store.save_state("abc123", state)
    loaded = store.load_state("abc123")

    assert loaded["task_id"] == "abc123"
    assert loaded["user_request"] == "fix bug"

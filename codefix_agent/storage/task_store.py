from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from codefix_agent.config import get_settings


class TaskStore:
    """File-based task state and artifact storage."""

    def __init__(self, home: Path | None = None) -> None:
        settings = get_settings()
        self.home = Path(home or settings.codefix_home)
        self.tasks_dir = self.home / "tasks"
        self.workspaces_dir = self.home / "workspaces"
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)

    def task_dir(self, task_id: str) -> Path:
        path = self.tasks_dir / task_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def save_state(self, task_id: str, state: Any) -> Path:
        state_path = self.task_dir(task_id) / "state.json"
        if hasattr(state, "model_dump"):
            payload = state.model_dump(mode="json")
        else:
            payload = state
        with state_path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, indent=2, ensure_ascii=False)
        return state_path

    def load_state(self, task_id: str) -> dict[str, Any]:
        state_path = self.task_dir(task_id) / "state.json"
        if not state_path.exists():
            raise FileNotFoundError(f"Task state not found: {task_id}")
        with state_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def write_artifact(self, task_id: str, name: str, content: str) -> Path:
        path = self.task_dir(task_id) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as file:
            file.write(content)
        return path

    def read_artifact(self, task_id: str, name: str) -> str:
        path = self.task_dir(task_id) / name
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def append_tool_call(self, task_id: str, record: dict[str, Any]) -> None:
        path = self.task_dir(task_id) / "tool_calls.jsonl"
        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def read_tool_calls(self, task_id: str) -> list[dict[str, Any]]:
        path = self.task_dir(task_id) / "tool_calls.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

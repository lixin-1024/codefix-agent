from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from codefix_agent.config import get_settings
from codefix_agent.workspace.security import IGNORED_DIRS


class Workspace(BaseModel):
    task_id: str
    original_repo_path: str
    workspace_path: str
    strategy: str
    warning: str | None = None


class WorkspaceManager:
    """Creates isolated workspaces and keeps the original repository untouched."""

    def __init__(self, home: Path | None = None) -> None:
        settings = get_settings()
        self.home = Path(home or settings.codefix_home)
        self.workspaces_dir = self.home / "workspaces"
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)

    def create_workspace(self, repo_path: str | Path, task_id: str) -> Workspace:
        source = Path(repo_path).expanduser().resolve()
        if not source.exists() or not source.is_dir():
            raise ValueError(f"repo_path does not exist or is not a directory: {source}")

        workspace_path = (self.workspaces_dir / task_id).resolve()
        if workspace_path.exists():
            raise ValueError(f"workspace already exists for task_id={task_id}")

        if self._is_standalone_git_repo(source):
            try:
                self._create_git_worktree(source, workspace_path)
                return Workspace(
                    task_id=task_id,
                    original_repo_path=str(source),
                    workspace_path=str(workspace_path),
                    strategy="git_worktree",
                )
            except Exception as exc:  # pragma: no cover - platform/git dependent fallback
                warning = f"git worktree failed, used copy fallback: {exc}"
                self._copy_and_initialize_baseline(source, workspace_path)
                return Workspace(
                    task_id=task_id,
                    original_repo_path=str(source),
                    workspace_path=str(workspace_path),
                    strategy="copy",
                    warning=warning,
                )

        self._copy_and_initialize_baseline(source, workspace_path)
        return Workspace(
            task_id=task_id,
            original_repo_path=str(source),
            workspace_path=str(workspace_path),
            strategy="copy",
            warning="repo_path is not a standalone Git repository; used copy fallback with a local baseline commit",
        )

    def get_workspace_path(self, task_id: str) -> Path | None:
        candidate = self.workspaces_dir / task_id
        return candidate.resolve() if candidate.exists() else None

    def cleanup_workspace(
        self,
        task_id: str,
        original_repo_path: str | None = None,
        strategy: str | None = None,
    ) -> bool:
        workspace_path = self.workspaces_dir / task_id
        if not workspace_path.exists():
            return False

        if strategy == "git_worktree" and original_repo_path:
            result = subprocess.run(
                ["git", "-C", original_repo_path, "worktree", "remove", "--force", str(workspace_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0:
                return True

        shutil.rmtree(workspace_path)
        return True

    def _is_standalone_git_repo(self, repo_path: Path) -> bool:
        result = subprocess.run(
            ["git", "-C", str(repo_path), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return False
        try:
            return Path(result.stdout.strip()).resolve() == repo_path.resolve()
        except OSError:
            return False

    def _create_git_worktree(self, source: Path, workspace_path: Path) -> None:
        subprocess.run(
            ["git", "-C", str(source), "worktree", "add", "--detach", str(workspace_path), "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def _copy_and_initialize_baseline(self, source: Path, workspace_path: Path) -> None:
        def ignore(_dir: str, names: list[str]) -> set[str]:
            return {name for name in names if name in IGNORED_DIRS or name == ".codefix"}

        shutil.copytree(source, workspace_path, ignore=ignore)
        self._ensure_git_baseline(workspace_path)

    def _ensure_git_baseline(self, workspace_path: Path) -> None:
        if (workspace_path / ".git").exists():
            return
        subprocess.run(["git", "init"], cwd=workspace_path, capture_output=True, text=True, timeout=30)
        subprocess.run(["git", "add", "."], cwd=workspace_path, capture_output=True, text=True, timeout=30)
        subprocess.run(
            [
                "git",
                "-c",
                "user.email=codefix@example.local",
                "-c",
                "user.name=CodeFix Agent",
                "commit",
                "-m",
                "CodeFix baseline",
            ],
            cwd=workspace_path,
            capture_output=True,
            text=True,
            timeout=30,
        )

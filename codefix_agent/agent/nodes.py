from __future__ import annotations

import uuid
from pathlib import Path

from codefix_agent.agent.state import CodeAgentState
from codefix_agent.llm.client import LLMClient
from codefix_agent.llm.schemas import EditOperation
from codefix_agent.storage.logger import ToolLogger
from codefix_agent.storage.task_store import TaskStore
from codefix_agent.tools.base import ToolContext, ToolResult
from codefix_agent.tools.file_tools import FileTools
from codefix_agent.tools.git_tools import GitTools
from codefix_agent.tools.search_tools import SearchTools
from codefix_agent.tools.shell_tools import ShellTools
from codefix_agent.utils.text import extract_keywords, truncate_text
from codefix_agent.workspace.manager import WorkspaceManager
from codefix_agent.workspace.security import IGNORED_DIRS, is_binary_file, is_sensitive_path


def initialize_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "initialize"
    state.status = "planning"
    if not state.task_id:
        state.task_id = uuid.uuid4().hex[:12]
    workspace = WorkspaceManager().create_workspace(state.repo_path, state.task_id)
    state.repo_path = workspace.original_repo_path
    state.workspace_path = workspace.workspace_path
    state.workspace_strategy = workspace.strategy
    if workspace.warning:
        state.error_messages.append(workspace.warning)
    state.touch()
    return state


def repo_scan_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "repo_scan"
    root = Path(state.workspace_path)
    key_files = _find_key_files(root)
    tree = _build_tree(root)
    project_types = _detect_project_types(root, key_files)
    state.repo_summary = "\n".join(
        [
            f"Workspace: {root}",
            f"Project types: {', '.join(project_types) or 'unknown'}",
            f"Key files: {', '.join(key_files) or 'none'}",
            "Tree:",
            tree,
        ]
    )
    state.touch()
    return state


def context_retrieval_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "context_retrieval"
    logger = _logger(state)
    context = _tool_context(state, approved=False)
    search = SearchTools(context, logger)
    files = _rank_candidate_files(state)

    for keyword in extract_keywords(state.user_request):
        result = search.grep_search(keyword)
        if result.success:
            for item in result.data.get("results", []):
                path = str(item["path"])
                if path not in files:
                    files.append(path)
        if len(files) >= 8:
            break

    if not files:
        files = _fallback_source_files(Path(state.workspace_path))

    files = files[:8]
    file_tools = FileTools(context, logger)
    file_context: dict[str, str] = {}
    for path in files:
        read_result = file_tools.read_file(path, 1, 220)
        if read_result.success:
            file_context[path] = read_result.output

    state.relevant_files = list(file_context.keys())
    state.file_context = file_context
    state.tool_calls = logger.read_all()
    state.touch()
    return state


def planning_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "planning"
    state.status = "waiting_approval"
    plan = LLMClient().plan(
        {
            "repo_summary": state.repo_summary,
            "relevant_files": state.relevant_files,
            "file_context": state.file_context,
            "user_request": state.user_request,
            "test_command": state.test_command,
            "feedback": state.approval_feedback,
        }
    )
    state.plan = plan
    if plan.test_command and not state.test_command:
        state.test_command = plan.test_command
    state.touch()
    return state


def human_approval_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "human_approval"
    if state.approval_action == "approve":
        state.approved = True
        state.status = "running"
    elif state.approval_action == "reject":
        state.approved = False
        state.status = "rejected"
    elif state.approval_action == "revise":
        state.approved = False
        state.status = "planning"
    else:
        state.status = "waiting_approval"
    state.touch()
    return state


def execution_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "execution"
    state.status = "running"
    logger = _logger(state)
    context = _tool_context(state, approved=True)
    file_tools = FileTools(context, logger)

    operations = state.pending_operations
    if operations:
        state.pending_operations = []
    else:
        decision = LLMClient().edit(
            {
                "user_request": state.user_request,
                "plan": state.plan.model_dump(mode="json") if state.plan else None,
                "relevant_files": state.relevant_files,
                "file_context": state.file_context,
                "test_command": state.test_command,
            }
        )
        operations = decision.operations

    for operation in operations:
        result = _apply_operation(file_tools, operation)
        if not result.success:
            state.error_messages.append(f"{operation.tool_name} failed for {operation.path}: {result.error}")

    git = GitTools(context, logger)
    status = git.git_status()
    diff = git.git_diff()
    if status.success:
        state.modified_files = _parse_status_files(status.data.get("files", []))
    if diff.success:
        state.final_diff = diff.output
    state.tool_calls = logger.read_all()
    state.touch()
    return state


def verification_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "verification"
    logger = _logger(state)
    context = _tool_context(state, approved=True)
    shell = ShellTools(context, logger)
    result = shell.run_tests(state.test_command)
    log_path = TaskStore().write_artifact(state.task_id, "test.log", result.output)
    state.test_result = {
        "passed": result.success,
        "summary": result.data.get("summary") if result.data else result.error,
        "log_path": str(log_path),
        "exit_code": result.data.get("exit_code") if result.data else None,
    }
    if not result.success:
        state.error_messages.append(state.test_result["summary"] or "Tests failed")
    state.tool_calls = logger.read_all()
    state.touch()
    return state


def self_debug_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "self_debug"
    state.retry_count += 1
    analysis = LLMClient().debug(
        {
            "user_request": state.user_request,
            "plan": state.plan.model_dump(mode="json") if state.plan else None,
            "test_result": state.test_result,
            "final_diff": state.final_diff,
            "file_context": state.file_context,
            "retry_count": state.retry_count,
        }
    )
    state.error_messages.append(f"Debug attempt {state.retry_count}: {analysis.failure_summary}")
    state.pending_operations = analysis.operations if analysis.should_retry else []
    state.touch()
    return state


def reporter_node(state: CodeAgentState) -> CodeAgentState:
    state.current_stage = "reporter"
    logger = _logger(state)
    context = _tool_context(state, approved=state.approved)
    git = GitTools(context, logger)
    diff_result = git.git_diff()
    patch_result = git.generate_patch_file()
    if diff_result.success:
        state.final_diff = diff_result.output
    if patch_result.success:
        state.patch_file_path = patch_result.data.get("patch_path")

    report = LLMClient().report(
        {
            "user_request": state.user_request,
            "modified_files": state.modified_files,
            "test_result": state.test_result or {"passed": False},
            "test_command": state.test_command,
            "final_diff": truncate_text(state.final_diff, 6000),
            "error_messages": state.error_messages,
        }
    )
    state.final_answer = report.summary
    state.commit_message = report.commit_message
    state.pr_description = report.pr_description
    if not state.modified_files:
        state.modified_files = report.modified_files

    report_md = _render_report_markdown(state)
    state.report_path = str(TaskStore().write_artifact(state.task_id, "report.md", report_md))
    state.status = _final_status(state)
    state.tool_calls = logger.read_all()
    state.touch()
    return state


def should_retry(state: CodeAgentState) -> bool:
    failed = not bool((state.test_result or {}).get("passed"))
    return failed and state.retry_count < state.max_retries


def _apply_operation(file_tools: FileTools, operation: EditOperation) -> ToolResult:
    if operation.tool_name == "edit_file":
        if operation.old_text is None or operation.new_text is None:
            return ToolResult(tool_name="edit_file", success=False, error="edit_file requires old_text and new_text")
        return file_tools.edit_file(operation.path, operation.old_text, operation.new_text)
    if operation.tool_name == "write_file":
        if operation.content is None:
            return ToolResult(tool_name="write_file", success=False, error="write_file requires content")
        return file_tools.write_file(operation.path, operation.content)
    return ToolResult(tool_name=operation.tool_name, success=False, error="unsupported operation")


def _tool_context(state: CodeAgentState, approved: bool) -> ToolContext:
    return ToolContext(
        workspace_path=state.workspace_path,
        task_id=state.task_id,
        approved=approved,
        task_dir=str(TaskStore().task_dir(state.task_id)),
    )


def _logger(state: CodeAgentState) -> ToolLogger:
    return ToolLogger(TaskStore().task_dir(state.task_id))


def _find_key_files(root: Path) -> list[str]:
    candidates = [
        "README.md",
        "pyproject.toml",
        "requirements.txt",
        "setup.py",
        "package.json",
        "Dockerfile",
        "Makefile",
    ]
    keys = [name for name in candidates if (root / name).exists()]
    for test_dir in ("tests", "test"):
        if (root / test_dir).is_dir():
            keys.append(test_dir + "/")
    return keys


def _build_tree(root: Path, max_depth: int = 3, max_entries: int = 120) -> str:
    lines: list[str] = []
    count = 0
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().lower()):
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        if len(rel.parts) > max_depth:
            continue
        if is_sensitive_path(path):
            continue
        indent = "  " * (len(rel.parts) - 1)
        suffix = "/" if path.is_dir() else ""
        lines.append(f"{indent}{path.name}{suffix}")
        count += 1
        if count >= max_entries:
            lines.append("... [tree truncated]")
            break
    return "\n".join(lines)


def _detect_project_types(root: Path, key_files: list[str]) -> list[str]:
    types: list[str] = []
    if "pyproject.toml" in key_files or "requirements.txt" in key_files:
        types.append("Python")
    if (root / "app").exists() and any("fastapi" in _safe_read(path).lower() for path in root.rglob("*.py")):
        types.append("FastAPI")
    if "package.json" in key_files:
        types.append("Node/Frontend")
    return types


def _safe_read(path: Path) -> str:
    try:
        if path.stat().st_size > 300_000 or is_binary_file(path) or is_sensitive_path(path):
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _rank_candidate_files(state: CodeAgentState) -> list[str]:
    files: list[str] = []
    request = state.user_request.lower()
    root = Path(state.workspace_path)
    hints = {
        "register": ["main.py", "users.py", "test_users.py"],
        "email": ["users.py", "main.py", "test_users.py"],
        "pytest": ["tests", "test"],
    }
    for keyword, names in hints.items():
        if keyword in request or ("注册" in request and keyword == "register") or ("邮箱" in request and keyword == "email"):
            for path in root.rglob("*"):
                if path.is_file() and path.name in names and not _excluded(path):
                    files.append(path.relative_to(root).as_posix())
    for key_file in ("README.md", "pyproject.toml", "requirements.txt"):
        if (root / key_file).is_file():
            files.append(key_file)
    return _dedupe(files)


def _fallback_source_files(root: Path) -> list[str]:
    files: list[str] = []
    for pattern in ("*.py", "*.md", "*.toml", "*.txt"):
        for path in root.rglob(pattern):
            if not _excluded(path):
                files.append(path.relative_to(root).as_posix())
            if len(files) >= 8:
                return files
    return files


def _excluded(path: Path) -> bool:
    return any(part in IGNORED_DIRS for part in path.parts) or is_sensitive_path(path)


def _dedupe(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def _parse_status_files(lines: list[str]) -> list[str]:
    files: list[str] = []
    for line in lines:
        if len(line) >= 4:
            files.append(line[3:])
    return files


def _final_status(state: CodeAgentState) -> str:
    if state.status == "rejected":
        return "rejected"
    if state.test_result and state.test_result.get("passed"):
        return "completed"
    return "failed"


def _render_report_markdown(state: CodeAgentState) -> str:
    test_status = "passed" if (state.test_result or {}).get("passed") else "failed"
    errors = "\n".join(f"- {message}" for message in state.error_messages[-8:]) or "- None"
    files = "\n".join(f"- {path}" for path in state.modified_files) or "- None"
    return f"""# CodeFix Agent Report

## Summary
{state.final_answer}

## Modified Files
{files}

## Tests
- Command: `{state.test_command or 'pytest'}`
- Status: {test_status}
- Log: `{(state.test_result or {}).get('log_path', '')}`

## Errors / Risks
{errors}

## Commit Message
```text
{state.commit_message}
```

## PR Description
{state.pr_description}

## Workspace
`{state.workspace_path}`

## Patch
`{state.patch_file_path or ''}`
"""

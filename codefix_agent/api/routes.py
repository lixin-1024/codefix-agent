from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from codefix_agent.agent.graph import CodeFixAgentRunner
from codefix_agent.agent.state import CodeAgentState
from codefix_agent.api.schemas import ApprovalRequest, TaskCreateRequest, TaskCreateResponse, TaskStateResponse
from codefix_agent.storage.task_store import TaskStore

router = APIRouter(prefix="/api", tags=["tasks"])


@router.post("/tasks", response_model=TaskCreateResponse)
def create_task(request: TaskCreateRequest) -> TaskCreateResponse:
    try:
        state = CodeFixAgentRunner().create_task(
            repo_path=request.repo_path,
            user_request=request.user_request,
            test_command=request.test_command,
            max_retries=request.max_retries,
        )
        return TaskCreateResponse(
            task_id=state.task_id,
            status=state.status,
            message="Plan generated; waiting for approval.",
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tasks/{task_id}", response_model=TaskStateResponse)
def get_task(task_id: str) -> TaskStateResponse:
    return _state_response(_load(task_id))


@router.post("/tasks/{task_id}/approve", response_model=TaskStateResponse)
def approve_task(task_id: str, request: ApprovalRequest) -> TaskStateResponse:
    try:
        state = CodeFixAgentRunner().approve_task(task_id, request.action, request.feedback)
        return _state_response(state)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tasks/{task_id}/diff", response_class=PlainTextResponse)
def get_diff(task_id: str) -> str:
    store = TaskStore()
    try:
        state = _load(task_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return store.read_artifact(task_id, "final.diff") or state.final_diff


@router.get("/tasks/{task_id}/logs")
def get_logs(task_id: str) -> list[dict]:
    try:
        _load(task_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return TaskStore().read_tool_calls(task_id)


@router.post("/tasks/{task_id}/cleanup")
def cleanup_task(task_id: str) -> dict[str, bool]:
    try:
        cleaned = CodeFixAgentRunner().cleanup_task(task_id)
        return {"cleaned": cleaned}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _load(task_id: str) -> CodeAgentState:
    return CodeFixAgentRunner().load_state(task_id)


def _state_response(state: CodeAgentState) -> TaskStateResponse:
    return TaskStateResponse(
        task_id=state.task_id,
        status=state.status,
        current_stage=state.current_stage,
        repo_path=state.repo_path,
        workspace_path=state.workspace_path,
        user_request=state.user_request,
        repo_summary=state.repo_summary,
        relevant_files=state.relevant_files,
        plan=state.plan.model_dump(mode="json") if state.plan else None,
        approved=state.approved,
        modified_files=state.modified_files,
        test_result=state.test_result,
        retry_count=state.retry_count,
        max_retries=state.max_retries,
        final_answer=state.final_answer,
        commit_message=state.commit_message,
        pr_description=state.pr_description,
        patch_file_path=state.patch_file_path,
        report_path=state.report_path,
    )

from __future__ import annotations

from codefix_agent.agent.nodes import (
    context_retrieval_node,
    execution_node,
    human_approval_node,
    initialize_node,
    planning_node,
    reporter_node,
    repo_scan_node,
    self_debug_node,
    should_retry,
    verification_node,
)
from codefix_agent.agent.state import CodeAgentState
from codefix_agent.storage.task_store import TaskStore
from codefix_agent.workspace.manager import WorkspaceManager


def build_langgraph():
    """Build the LangGraph workflow when langgraph is installed."""

    try:
        from langgraph.graph import END, StateGraph
    except Exception:
        return None

    workflow = StateGraph(CodeAgentState)
    workflow.add_node("initialize", initialize_node)
    workflow.add_node("repo_scan", repo_scan_node)
    workflow.add_node("context_retrieval", context_retrieval_node)
    workflow.add_node("planning", planning_node)
    workflow.add_node("human_approval", human_approval_node)
    workflow.add_node("execution", execution_node)
    workflow.add_node("verification", verification_node)
    workflow.add_node("self_debug", self_debug_node)
    workflow.add_node("reporter", reporter_node)

    workflow.set_entry_point("initialize")
    workflow.add_edge("initialize", "repo_scan")
    workflow.add_edge("repo_scan", "context_retrieval")
    workflow.add_edge("context_retrieval", "planning")
    workflow.add_edge("planning", "human_approval")
    workflow.add_conditional_edges(
        "human_approval",
        lambda state: "approve" if state.approved else ("reject" if state.status == "rejected" else "wait"),
        {"approve": "execution", "reject": "reporter", "wait": END},
    )
    workflow.add_edge("execution", "verification")
    workflow.add_conditional_edges(
        "verification",
        lambda state: "retry" if should_retry(state) else "report",
        {"retry": "self_debug", "report": "reporter"},
    )
    workflow.add_edge("self_debug", "execution")
    workflow.add_edge("reporter", END)
    return workflow.compile()


class CodeFixAgentRunner:
    """Synchronous runner used by CLI and API to support approval pauses."""

    def __init__(self, store: TaskStore | None = None) -> None:
        self.store = store or TaskStore()

    def create_task(
        self,
        repo_path: str,
        user_request: str,
        test_command: str | None = None,
        max_retries: int = 2,
    ) -> CodeAgentState:
        state = CodeAgentState(
            repo_path=repo_path,
            user_request=user_request,
            test_command=test_command,
            max_retries=max_retries,
        )
        for node in (initialize_node, repo_scan_node, context_retrieval_node, planning_node, human_approval_node):
            state = node(state)
            self.store.save_state(state.task_id, state)
        return state

    def approve_task(
        self,
        task_id: str,
        action: str,
        feedback: str | None = None,
    ) -> CodeAgentState:
        state = self.load_state(task_id)
        if action not in {"approve", "reject", "revise"}:
            raise ValueError("action must be approve, reject, or revise")
        state.approval_action = action  # type: ignore[assignment]
        state.approval_feedback = feedback
        state = human_approval_node(state)
        self.store.save_state(task_id, state)

        if action == "revise":
            state = planning_node(state)
            state.approval_action = None
            state = human_approval_node(state)
            self.store.save_state(task_id, state)
            return state

        if action == "reject":
            state = reporter_node(state)
            self.store.save_state(task_id, state)
            return state

        return self.run_after_approval(state)

    def run_after_approval(self, state: CodeAgentState) -> CodeAgentState:
        state = execution_node(state)
        self.store.save_state(state.task_id, state)
        while True:
            state = verification_node(state)
            self.store.save_state(state.task_id, state)
            if not should_retry(state):
                break
            before = state.retry_count
            state = self_debug_node(state)
            self.store.save_state(state.task_id, state)
            if not state.pending_operations or state.retry_count == before:
                break
            state = execution_node(state)
            self.store.save_state(state.task_id, state)
        state = reporter_node(state)
        self.store.save_state(state.task_id, state)
        return state

    def load_state(self, task_id: str) -> CodeAgentState:
        return CodeAgentState.model_validate(self.store.load_state(task_id))

    def cleanup_task(self, task_id: str) -> bool:
        state = self.load_state(task_id)
        return WorkspaceManager().cleanup_workspace(task_id, state.repo_path, state.workspace_strategy)

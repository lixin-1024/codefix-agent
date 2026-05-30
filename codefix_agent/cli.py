from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from codefix_agent.agent.graph import CodeFixAgentRunner
from codefix_agent.agent.state import CodeAgentState
from codefix_agent.storage.task_store import TaskStore

app = typer.Typer(help="CodeFix Agent CLI")
console = Console()


@app.command()
def run(
    repo: Path = typer.Option(..., "--repo", help="Local repository path"),
    task: str = typer.Option(..., "--task", help="Natural-language task"),
    test: str | None = typer.Option(None, "--test", help="Test command, e.g. pytest"),
    max_retries: int = typer.Option(2, "--max-retries", min=0, max=5),
    yes: bool = typer.Option(False, "--yes", "-y", help="Approve the first plan without prompting"),
) -> None:
    """Create a task, show the plan, ask approval, then execute and report."""

    runner = CodeFixAgentRunner()
    state = runner.create_task(str(repo), task, test, max_retries)
    _print_state_intro(state)
    _print_plan(state)

    while True:
        if yes:
            choice = "y"
        else:
            choice = typer.prompt("Approve this plan? [y/n/r]", default="y").strip().lower()
        if choice in {"y", "yes"}:
            state = runner.approve_task(state.task_id, "approve")
            break
        if choice in {"n", "no"}:
            state = runner.approve_task(state.task_id, "reject")
            break
        if choice in {"r", "revise"}:
            feedback = typer.prompt("Revision feedback")
            state = runner.approve_task(state.task_id, "revise", feedback)
            _print_plan(state)
            yes = False
            continue
        console.print("[red]Please enter y, n, or r.[/red]")

    _print_final(state)


@app.command()
def status(task_id: str = typer.Option(..., "--task-id")) -> None:
    """Show saved task status."""

    state = CodeFixAgentRunner().load_state(task_id)
    _print_state_intro(state)
    if state.plan:
        _print_plan(state)
    _print_final(state, include_diff=False)


@app.command()
def diff(task_id: str = typer.Option(..., "--task-id")) -> None:
    """Show saved final diff."""

    store = TaskStore()
    state = CodeFixAgentRunner().load_state(task_id)
    diff_text = store.read_artifact(task_id, "final.diff") or state.final_diff
    console.print(Syntax(diff_text or "No diff available.", "diff", word_wrap=True))


@app.command()
def cleanup(task_id: str = typer.Option(..., "--task-id")) -> None:
    """Remove an isolated workspace."""

    cleaned = CodeFixAgentRunner().cleanup_task(task_id)
    console.print(f"cleaned={cleaned}")


def _print_state_intro(state: CodeAgentState) -> None:
    table = Table(title="CodeFix Task")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("task_id", state.task_id)
    table.add_row("status", state.status)
    table.add_row("stage", state.current_stage)
    table.add_row("workspace", state.workspace_path)
    table.add_row("strategy", state.workspace_strategy or "")
    console.print(table)
    if state.repo_summary:
        console.print(Panel(state.repo_summary, title="Repo Summary", expand=False))


def _print_plan(state: CodeAgentState) -> None:
    if not state.plan:
        console.print("[yellow]No plan generated.[/yellow]")
        return
    plan = state.plan
    markdown = f"""## Plan

**Problem**: {plan.problem_understanding}

**Files to inspect**: {", ".join(plan.files_to_inspect) or "N/A"}

**Files to modify**: {", ".join(plan.files_to_modify) or "N/A"}

**Steps**
{chr(10).join(f"- {step}" for step in plan.steps)}

**Test strategy**: {plan.test_strategy}

**Risks**
{chr(10).join(f"- {risk}" for risk in plan.risks) or "- None"}
"""
    console.print(Markdown(markdown))


def _print_final(state: CodeAgentState, include_diff: bool = True) -> None:
    console.print(Panel(state.final_answer or "Task finished.", title=f"Final: {state.status}"))
    if state.test_result:
        console.print(f"Tests passed: {state.test_result.get('passed')} | log: {state.test_result.get('log_path')}")
    console.print(f"Workspace: {state.workspace_path}")
    console.print(f"Patch: {state.patch_file_path}")
    console.print(f"Report: {state.report_path}")
    if state.commit_message:
        console.print(Panel(state.commit_message, title="Commit Message", expand=False))
    if state.pr_description:
        console.print(Markdown("## PR Description\n" + state.pr_description))
    if include_diff and state.final_diff:
        console.print(Syntax(state.final_diff, "diff", word_wrap=True))

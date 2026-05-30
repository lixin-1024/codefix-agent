from __future__ import annotations

from fastapi import FastAPI

from codefix_agent.api.routes import router

app = FastAPI(
    title="CodeFix Agent",
    description="A lightweight GitHub Issue-style coding agent with planning, approval, execution, tests, and diff reporting.",
    version="0.1.0",
)

app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

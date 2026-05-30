from __future__ import annotations

from codefix_agent.llm.schemas import DebugAnalysis, EditDecision, EditOperation, PlanOutput, ReportOutput


class MockLLM:
    """Deterministic local LLM fallback used when no API key is configured."""

    def plan(self, payload: dict) -> PlanOutput:
        request = payload.get("user_request", "")
        return PlanOutput(
            problem_understanding=(
                "用户希望修复注册接口在重复邮箱场景下没有返回 HTTP 409 的问题。"
                "需要定位 /register 路由与用户创建逻辑，确保重复邮箱被转换为明确的业务错误。"
            ),
            files_to_inspect=["app/main.py", "app/users.py", "tests/test_users.py", "README.md"],
            files_to_modify=["app/main.py"],
            steps=[
                "阅读路由层和用户创建函数，确认重复邮箱异常的传播方式。",
                "在 FastAPI 路由层捕获重复邮箱异常并返回 HTTP 409。",
                "运行 pytest 验证重复邮箱测试和正常注册测试均通过。",
            ],
            test_strategy="执行 pytest，重点关注 tests/test_users.py 中的重复邮箱用例。",
            risks=["异常消息需要与测试期望兼容。", "只修改隔离 workspace，避免影响原始仓库。"],
            test_command=payload.get("test_command") or "pytest",
        )

    def edit(self, payload: dict) -> EditDecision:
        return EditDecision(
            rationale="MockLLM 针对示例 FastAPI bug 选择最小修改：在路由层捕获 ValueError 并转为 409。",
            operations=[
                EditOperation(
                    tool_name="edit_file",
                    path="app/main.py",
                    old_text="from fastapi import FastAPI\n",
                    new_text="from fastapi import FastAPI, HTTPException\n",
                    reason="需要返回标准 HTTPException。",
                ),
                EditOperation(
                    tool_name="edit_file",
                    path="app/main.py",
                    old_text=(
                        "@app.post(\"/register\", status_code=201)\n"
                        "def register_user(payload: RegisterRequest) -> UserResponse:\n"
                        "    user = create_user(payload.email, payload.password)\n"
                        "    return UserResponse(**user)\n"
                    ),
                    new_text=(
                        "@app.post(\"/register\", status_code=201)\n"
                        "def register_user(payload: RegisterRequest) -> UserResponse:\n"
                        "    try:\n"
                        "        user = create_user(payload.email, payload.password)\n"
                        "    except ValueError as exc:\n"
                        "        raise HTTPException(status_code=409, detail=\"Email already registered\") from exc\n"
                        "    return UserResponse(**user)\n"
                    ),
                    reason="将重复邮箱错误映射为 HTTP 409。",
                ),
            ],
            follow_up_commands=[payload.get("test_command") or "pytest"],
        )

    def debug(self, payload: dict) -> DebugAnalysis:
        return DebugAnalysis(
            failure_summary="MockLLM 未识别出新的可自动修复失败。",
            suspected_cause="测试失败可能来自环境依赖或示例代码结构与固定编辑模板不一致。",
            operations=[],
            should_retry=False,
        )

    def report(self, payload: dict) -> ReportOutput:
        test_result = payload.get("test_result") or {}
        passed = bool(test_result.get("passed"))
        return ReportOutput(
            summary="已在隔离工作区中完成重复邮箱注册错误处理修复，并生成 diff 与 patch。",
            modified_files=payload.get("modified_files") or [],
            test_status="passed" if passed else "failed",
            risks=[] if passed else ["测试未完全通过，需要人工检查失败日志。"],
            commit_message="fix: return 409 for duplicate registration email",
            pr_description=(
                "## Summary\n"
                "- Convert duplicate registration email errors into HTTP 409 responses\n"
                "- Keep the change localized to the FastAPI register endpoint\n\n"
                "## Tests\n"
                f"- `{payload.get('test_command') or 'pytest'}`: {'passed' if passed else 'failed'}\n"
            ),
        )

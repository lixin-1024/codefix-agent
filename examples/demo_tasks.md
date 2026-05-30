# Demo Tasks

## MockLLM dry-run demo

```bash
python -m codefix_agent run \
  --repo examples/buggy_fastapi_app \
  --task "修复注册接口重复邮箱时没有返回 409 的问题" \
  --test "pytest" \
  --max-retries 2
```

Approve the plan with `y`. CodeFix Agent will edit the isolated workspace, run tests, and print the final diff.

## API demo

```bash
uvicorn codefix_agent.main:app --reload
```

Open http://127.0.0.1:8000/docs and create a task using `/api/tasks`.

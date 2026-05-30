.PHONY: install test api demo

install:
	python -m pip install -e .

test:
	pytest

api:
	uvicorn codefix_agent.main:app --reload --host 0.0.0.0 --port 8000

demo:
	python -m codefix_agent run --repo examples/buggy_fastapi_app --task "修复注册接口重复邮箱时没有返回 409 的问题" --test "pytest" --max-retries 2

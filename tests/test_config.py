from __future__ import annotations

from codefix_agent.config import Settings


def test_dashscope_env_aliases(monkeypatch) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
    monkeypatch.setenv("QWEN_MODEL_NAME", "qwen-max")
    monkeypatch.setenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")

    settings = Settings(_env_file=None)

    assert settings.openai_api_key == "test-key"
    assert settings.model_name == "qwen-max"
    assert settings.openai_base_url == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    assert not settings.use_mock_llm

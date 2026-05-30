from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from codefix_agent.config import get_settings
from codefix_agent.llm.mock import MockLLM
from codefix_agent.llm.schemas import DebugAnalysis, EditDecision, PlanOutput, ReportOutput

T = TypeVar("T", bound=BaseModel)


class LLMClient:
    """OpenAI-compatible JSON client with MockLLM fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.mock = MockLLM()
        self._client = None
        if not self.settings.use_mock_llm:
            try:
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=self.settings.openai_api_key,
                    base_url=self.settings.openai_base_url,
                )
            except Exception:
                self._client = None

    @property
    def using_mock(self) -> bool:
        return self._client is None

    def invoke(self, messages: list[dict[str, str]]) -> str:
        if self.using_mock:
            return "{}"
        response = self._client.chat.completions.create(
            model=self.settings.model_name,
            messages=messages,
            temperature=0.2,
        )
        return response.choices[0].message.content or ""

    def plan(self, payload: dict) -> PlanOutput:
        if self.using_mock:
            return self.mock.plan(payload)
        return self._invoke_json("planner", payload, PlanOutput)

    def edit(self, payload: dict) -> EditDecision:
        if self.using_mock:
            return self.mock.edit(payload)
        return self._invoke_json("executor", payload, EditDecision)

    def debug(self, payload: dict) -> DebugAnalysis:
        if self.using_mock:
            return self.mock.debug(payload)
        return self._invoke_json("debugger", payload, DebugAnalysis)

    def report(self, payload: dict) -> ReportOutput:
        if self.using_mock:
            return self.mock.report(payload)
        return self._invoke_json("reporter", payload, ReportOutput)

    def _invoke_json(self, role: str, payload: dict, schema: type[T]) -> T:
        from codefix_agent.agent.prompts import PROMPTS

        schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        messages = [
            {"role": "system", "content": PROMPTS[role] + "\nReturn JSON only."},
            {
                "role": "user",
                "content": (
                    "Output must satisfy this JSON schema:\n"
                    f"{schema_json}\n\n"
                    "Input payload:\n"
                    f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
                ),
            },
        ]
        response = self._client.chat.completions.create(
            model=self.settings.model_name,
            messages=messages,
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        try:
            return schema.model_validate_json(content)
        except ValidationError:
            return schema.model_validate(json.loads(content))

"""Provider-agnostic LLM access with a deterministic stub for tests/local.

Adapters: AWS Bedrock, Azure OpenAI, Anthropic API, and a stub. All return the
same ``LLMResult`` JSON contract (answer + claims with chunk ids) so citation
verification is provider-independent.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any

from libs.common.config import Settings, get_settings
from libs.common.errors import UpstreamError
from libs.common.logging import get_logger
from libs.schemas.models import RetrievedChunk
from queryservice.core.prompting import PromptPackage

log = get_logger(__name__)

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class LLMResult:
    answer: str
    claims: list[dict[str, Any]] = field(default_factory=list)
    model: str = "stub-deterministic"
    usage: dict[str, Any] = field(default_factory=dict)


def _first_sentence(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    parts = re.split(r"(?<=[.!?])\s+", text)
    sentence = parts[0] if parts else text
    if len(sentence) < 20 and len(parts) > 1:
        sentence = f"{sentence} {parts[1]}"
    sentence = sentence[:limit].strip()
    if sentence and sentence[-1] not in ".!?":
        sentence += "."
    return sentence


def _parse_llm_json(text: str, model: str) -> LLMResult:
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\n?", "", candidate)
        candidate = re.sub(r"\n?```$", "", candidate).strip()
    match = _JSON_BLOCK.search(candidate)
    if match:
        candidate = match.group(0)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise UpstreamError(f"LLM did not return valid JSON: {exc}") from exc
    answer = str(data.get("answer", "")).strip()
    claims = data.get("claims", []) or []
    if not isinstance(claims, list):
        raise UpstreamError("LLM claims must be a list")
    return LLMResult(answer=answer, claims=claims, model=model)


class StubLLM:
    """Deterministic, offline model: composes claims from the top passages."""

    def __init__(self, model: str = "stub-deterministic") -> None:
        self.model = model

    async def generate(
        self,
        question: str,
        passages: list[RetrievedChunk],
        prompt: PromptPackage | None = None,
    ) -> LLMResult:
        claims: list[dict[str, Any]] = []
        for rc in passages:
            if rc.score <= 0:
                continue
            sentence = _first_sentence(rc.chunk.text)
            if len(sentence.split()) < 5:
                continue
            claims.append({"text": sentence, "chunk_ids": [rc.chunk.chunk_id]})
            if len(claims) >= 3:
                break
        answer = " ".join(f"{c['text']} [{i + 1}]" for i, c in enumerate(claims))
        return LLMResult(answer=answer, claims=claims, model=self.model)


class BedrockLLM:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.bedrock_model_id

    async def generate(self, question, passages, prompt: PromptPackage | None = None) -> LLMResult:
        import boto3

        def _invoke() -> str:
            client = boto3.client("bedrock-runtime", region_name=self.settings.aws_region)
            body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": self.settings.llm_max_tokens,
                "system": prompt.system if prompt else "",
                "messages": [{"role": "user", "content": prompt.user if prompt else question}],
            }
            response = client.invoke_model(modelId=self.model, body=json.dumps(body))
            payload = json.loads(response["body"].read())
            return payload["content"][0]["text"]

        try:
            text = await asyncio.to_thread(_invoke)
        except Exception as exc:  # noqa: BLE001
            raise UpstreamError(f"bedrock call failed: {exc}") from exc
        return _parse_llm_json(text, self.model)


class AzureOpenAILLM:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.azure_openai_deployment

    async def generate(self, question, passages, prompt: PromptPackage | None = None) -> LLMResult:
        import httpx

        url = (
            f"{self.settings.azure_openai_endpoint.rstrip('/')}/openai/deployments/"
            f"{self.model}/chat/completions?api-version=2024-02-01"
        )
        payload = {
            "messages": [
                {"role": "system", "content": prompt.system if prompt else ""},
                {"role": "user", "content": prompt.user if prompt else question},
            ],
            "max_tokens": self.settings.llm_max_tokens,
            "temperature": 0,
        }
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    url, json=payload, headers={"api-key": self.settings.azure_openai_api_key}
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
        except Exception as exc:  # noqa: BLE001
            raise UpstreamError(f"azure openai call failed: {exc}") from exc
        return _parse_llm_json(text, self.model)


class AnthropicLLM:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.llm_model

    async def generate(self, question, passages, prompt: PromptPackage | None = None) -> LLMResult:
        import httpx

        payload = {
            "model": self.model,
            "max_tokens": self.settings.llm_max_tokens,
            "system": prompt.system if prompt else "",
            "messages": [{"role": "user", "content": prompt.user if prompt else question}],
        }
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    json=payload,
                    headers={
                        "x-api-key": self.settings.anthropic_api_key,
                        "anthropic-version": "2023-06-01",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                text = data["content"][0]["text"]
        except Exception as exc:  # noqa: BLE001
            raise UpstreamError(f"anthropic call failed: {exc}") from exc
        return _parse_llm_json(text, self.model)


def get_llm(settings: Settings | None = None):
    settings = settings or get_settings()
    provider = settings.llm_provider.lower()
    if provider == "bedrock":
        return BedrockLLM(settings)
    if provider in {"azure", "azure_openai", "azure-openai"}:
        return AzureOpenAILLM(settings)
    if provider == "anthropic":
        return AnthropicLLM(settings)
    return StubLLM(settings.llm_model)

"""Answer orchestration: retrieve, prompt, generate, verify citations, cache."""

from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any

from libs.common.config import Settings, get_settings
from libs.common.errors import CitationVerificationError
from libs.common.logging import get_logger
from libs.common.metrics import INSIGHTS
from libs.schemas.models import AnswerWithCitations, QueryFilters
from queryservice.core.citation import build_citations, enforce_evidence_only
from queryservice.core.prompting import build_prompt
from queryservice.core.retrieval import RetrievalPipeline

log = get_logger(__name__)

INSUFFICIENT = "Insufficient evidence in the indexed filings to answer this question."


def _cache_key(
    tenant_id: str, question: str, filters: QueryFilters, top_k: int, version: str
) -> str:
    digest = hashlib.sha256(
        f"{tenant_id}|{question.strip().lower()}|{filters.model_dump_json()}|{top_k}|{version}".encode()
    ).hexdigest()
    return f"answer:{digest}"


class AnswerService:
    def __init__(
        self,
        retrieval: RetrievalPipeline,
        llm: Any,
        cache: Any,
        *,
        settings: Settings | None = None,
    ) -> None:
        self.retrieval = retrieval
        self.llm = llm
        self.cache = cache
        self.settings = settings or get_settings()

    def _insufficient(
        self, request_id: str, question: str, latency_ms: int, model: str
    ) -> AnswerWithCitations:
        INSIGHTS.labels("query-service").inc()
        return AnswerWithCitations(
            request_id=request_id,
            question=question,
            answer=INSUFFICIENT,
            claims=[],
            citations=[],
            insufficient_evidence=True,
            model=model,
            latency_ms=latency_ms,
            disclaimer=self.settings.disclaimer,
        )

    async def answer(
        self,
        tenant_id: str,
        question: str,
        *,
        filters: QueryFilters | None = None,
        top_k: int = 8,
    ) -> AnswerWithCitations:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        filters = filters or QueryFilters()
        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        model_name = getattr(self.llm, "model", "unknown")

        key = _cache_key(tenant_id, question, filters, top_k, self.settings.prompt_version)
        cached = await self.cache.get(key)
        if cached:
            answer = AnswerWithCitations.model_validate_json(cached)
            return answer.model_copy(update={"request_id": request_id, "latency_ms": 0})

        passages, _rewritten = await self.retrieval.retrieve(
            tenant_id, question, filters=filters, top_k=top_k
        )
        elapsed = lambda: int((time.perf_counter() - started) * 1000)  # noqa: E731

        if not passages or passages[0].score < self.settings.min_retrieval_score:
            return self._insufficient(request_id, question, elapsed(), model_name)

        prompt = build_prompt(question, passages)
        llm_result = await self.llm.generate(question, passages, prompt)

        if not llm_result.claims or llm_result.answer.strip().lower() == "insufficient evidence":
            return self._insufficient(request_id, question, elapsed(), model_name)

        try:
            claims, citations = build_citations(llm_result.claims, passages)
        except CitationVerificationError as exc:
            log.warning(
                "answer_rejected_unverifiable_citation", reason=str(exc), request_id=request_id
            )
            return self._insufficient(request_id, question, elapsed(), llm_result.model)

        answer_text = enforce_evidence_only(llm_result.answer)
        if not answer_text:
            return self._insufficient(request_id, question, elapsed(), llm_result.model)

        result = AnswerWithCitations(
            request_id=request_id,
            question=question,
            answer=answer_text,
            claims=claims,
            citations=citations,
            insufficient_evidence=False,
            model=llm_result.model,
            latency_ms=elapsed(),
            disclaimer=self.settings.disclaimer,
        )
        await self.cache.set(
            key, result.model_dump_json(), ttl_seconds=self.settings.answer_cache_ttl_seconds
        )
        return result

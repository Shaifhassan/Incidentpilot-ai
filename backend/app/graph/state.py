"""Strongly typed shared LangGraph state and runtime context."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict

from app.agents.llm import StructuredLLM
from app.agents.schemas import (
    EvaluationResult,
    IncidentAnalysis,
    RemediationPlan,
    ResearchPlan,
    RootCauseAnalysis,
)
from app.config import Settings
from app.schemas.report import Evidence, IncidentReport


class InvestigationCancelled(Exception):
    """Raised cooperatively between graph nodes when a user cancels an investigation."""


class EmitFn(Protocol):
    async def __call__(self, event_type: str, message: str, *, agent: str | None = None,
                       metadata: dict[str, Any] | None = None) -> None: ...


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    message: str
    conversation_context: str
    attachments: list[Evidence]
    analysis: IncidentAnalysis
    plan: ResearchPlan
    previous_queries: list[str]
    kb_results: list[Evidence]
    web_results: list[Evidence]
    candidates: list[Evidence]
    evidence: list[Evidence]
    root_cause: RootCauseAnalysis
    remediation: RemediationPlan
    evaluation: EvaluationResult
    iteration: int
    feedback: str | None
    suggested_queries: list[str]
    limitations: list[str]
    started_monotonic: float
    report: IncidentReport


async def _noop_emit(event_type: str, message: str, *, agent: str | None = None,
                     metadata: dict[str, Any] | None = None) -> None:
    return None


@dataclass(slots=True)
class GraphContext:
    """Dependencies injected into every node via LangGraph's runtime context."""

    llm: StructuredLLM
    settings: Settings
    retrieval: Any | None = None  # RetrievalPipeline
    web: Any | None = None  # TavilyClient
    reranker: Any | None = None
    user_id: uuid.UUID | None = None
    max_research_retries: int = 2
    web_enabled: bool = True
    emit: EmitFn = _noop_emit
    is_cancelled: Callable[[], bool] = lambda: False
    persist: Callable[[IncidentReport], Awaitable[None]] | None = None
    counters: dict[str, int] = field(default_factory=lambda: {"K": 0, "W": 0})

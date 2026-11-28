"""Structured incident result returned to clients and persisted with each investigation."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import Severity

RiskLevel = Literal["low", "medium", "high"]
SourceType = Literal["knowledge_base", "web", "attachment"]
Likelihood = Literal["most_likely", "plausible", "less_likely"]
Sufficiency = Literal["sufficient", "partial", "insufficient"]


class Evidence(BaseModel):
    """A piece of retrieved or supplied evidence. ``id`` is the citation handle (A1, K2, W3...)."""

    id: str
    source_type: SourceType
    title: str
    excerpt: str
    url: str | None = None
    document_id: str | None = None
    chunk_id: str | None = None
    technology: str | None = None
    category: str | None = None
    retrieved_at: datetime | None = None
    relevance_score: float | None = Field(
        default=None, description="Normalised reranker relevance (0-1). Not a calibrated probability."
    )
    official_source: bool = False


class Finding(BaseModel):
    statement: str
    evidence_ids: list[str] = Field(default_factory=list)


class ProbableCause(BaseModel):
    title: str
    description: str
    reasoning: str = Field(description="Inference connecting the evidence to this cause")
    likelihood: Likelihood = Field(description="Qualitative ranking; no numeric confidence is produced")
    evidence_ids: list[str] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)


class AlternativeExplanation(BaseModel):
    title: str
    description: str
    why_less_likely: str
    evidence_ids: list[str] = Field(default_factory=list)


class ActionStep(BaseModel):
    title: str
    description: str
    command: str | None = Field(default=None, description="Suggested command. Never executed automatically.")
    risk: RiskLevel = "low"
    expected_outcome: str = ""
    requires_human_approval: bool = True


class Citation(BaseModel):
    id: str
    title: str
    source_type: SourceType
    url: str | None = None
    document_id: str | None = None


class EvidenceSufficiency(BaseModel):
    status: Sufficiency
    rationale: str
    gaps: list[str] = Field(default_factory=list)


class IncidentReport(BaseModel):
    investigation_id: str
    title: str
    summary: str
    severity: Severity
    severity_rationale: str = ""
    category: str = "other"
    affected_technologies: list[str] = Field(default_factory=list)
    affected_services: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    error_codes: list[str] = Field(default_factory=list)
    observed_facts: list[Finding] = Field(default_factory=list, description="Facts directly visible in evidence")
    inferences: list[Finding] = Field(default_factory=list, description="Conclusions drawn from the facts")
    probable_causes: list[ProbableCause] = Field(default_factory=list)
    alternative_explanations: list[AlternativeExplanation] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    diagnostic_steps: list[ActionStep] = Field(default_factory=list)
    remediation_steps: list[ActionStep] = Field(default_factory=list)
    verification_steps: list[ActionStep] = Field(default_factory=list)
    rollback_steps: list[ActionStep] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    remaining_uncertainty: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    evidence_sufficiency: EvidenceSufficiency
    follow_up_answer: str | None = None
    iteration_count: int = 1
    research_queries: list[str] = Field(default_factory=list)
    duration_seconds: float = 0.0
    generated_at: datetime
    markdown: str = ""

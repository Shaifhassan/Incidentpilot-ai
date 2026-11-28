"""Pydantic structured outputs produced by each agent (LLM-facing; keep fields simple and documented)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import Severity
from app.schemas.report import ActionStep, AlternativeExplanation, Finding, ProbableCause, Sufficiency

IncidentCategory = Literal[
    "database_connectivity",
    "resource_exhaustion",
    "network_gateway",
    "disk_capacity",
    "cascading_failure",
    "application_error",
    "configuration",
    "security",
    "other",
]


class IncidentAnalysis(BaseModel):
    """Incident Analyzer output."""

    title: str = Field(description="Short incident title, max ~12 words")
    summary: str = Field(description="2-4 sentence neutral summary of what is happening")
    category: IncidentCategory = "other"
    severity: Severity = Severity.unknown
    severity_rationale: str = ""
    error_codes: list[str] = Field(default_factory=list, description="Exact error codes/messages, e.g. ORA-12541, HTTP 502")
    symptoms: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    key_observations: list[Finding] = Field(default_factory=list, description="Observed facts with evidence ids like A1")
    timeline: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    is_follow_up: bool = Field(default=False, description="True when the user asks about a previous investigation")
    follow_up_question: str | None = None


class ResearchQuery(BaseModel):
    query: str = Field(description="Concise, generic technical search query without hostnames, IPs or secrets")
    source: Literal["knowledge_base", "web", "both"] = "both"
    purpose: str = ""


class ResearchPlan(BaseModel):
    """Research Planner output."""

    queries: list[ResearchQuery] = Field(default_factory=list, description="2-5 targeted, non-repeating queries")
    rationale: str = ""


class RootCauseAnalysis(BaseModel):
    """Root Cause Investigator output."""

    observed_facts: list[Finding] = Field(default_factory=list)
    inferences: list[Finding] = Field(default_factory=list)
    probable_causes: list[ProbableCause] = Field(default_factory=list)
    alternative_explanations: list[AlternativeExplanation] = Field(default_factory=list)
    symptom_vs_cause_notes: list[str] = Field(default_factory=list)
    cross_source_correlations: list[str] = Field(default_factory=list)
    evidence_gaps: list[str] = Field(default_factory=list)


class RemediationPlan(BaseModel):
    """Remediation Agent output. Commands are suggestions for humans; never executed."""

    diagnostic_steps: list[ActionStep] = Field(default_factory=list)
    remediation_steps: list[ActionStep] = Field(default_factory=list)
    verification_steps: list[ActionStep] = Field(default_factory=list)
    rollback_steps: list[ActionStep] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class EvaluationResult(BaseModel):
    """Evaluation Agent output."""

    sufficiency: Sufficiency
    rationale: str
    evidence_coverage: str = ""
    contradictions: list[str] = Field(default_factory=list)
    relevance_issues: list[str] = Field(default_factory=list)
    completeness_gaps: list[str] = Field(default_factory=list)
    needs_more_research: bool = False
    feedback_for_planner: str = ""
    suggested_queries: list[str] = Field(default_factory=list)


class ReportNarrative(BaseModel):
    """Report Builder output; the rest of the report is assembled deterministically."""

    title: str
    summary: str = Field(description="Executive summary citing evidence ids in brackets, e.g. [A1][K2]")
    remaining_uncertainty: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    follow_up_answer: str | None = Field(default=None, description="Direct answer when the user asked a follow-up")

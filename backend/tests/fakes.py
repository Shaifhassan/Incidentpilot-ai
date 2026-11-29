"""Deterministic fakes for external services used across tests."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from app.agents.schemas import (
    EvaluationResult,
    IncidentAnalysis,
    RemediationPlan,
    ReportNarrative,
    ResearchPlan,
    ResearchQuery,
    RootCauseAnalysis,
)
from app.models.enums import AgentName, Severity
from app.schemas.report import ActionStep, Finding, ProbableCause
from app.tools.tavily import WebResult


class ScriptedLLM:
    """StructuredLLM fake. ``sufficiency_sequence`` drives the evaluation agent per round."""

    def __init__(self, sufficiency_sequence: list[str] | None = None, delay: float = 0.0,
                 fail_agent: AgentName | None = None) -> None:
        self.sufficiency_sequence = sufficiency_sequence or ["sufficient"]
        self.calls: dict[AgentName, int] = defaultdict(int)
        self.prompts: dict[AgentName, list[str]] = defaultdict(list)
        self.delay = delay
        self.fail_agent = fail_agent

    async def generate(self, agent: AgentName, system: str, user: str, schema: type) -> Any:
        self.calls[agent] += 1
        self.prompts[agent].append(user)
        if self.delay:
            await asyncio.sleep(self.delay)
        if agent == self.fail_agent:
            from app.core.errors import ProviderRateLimitError

            raise ProviderRateLimitError("OpenRouter rate limit reached; retry later")
        n = self.calls[agent]
        if agent == AgentName.incident_analyzer:
            return IncidentAnalysis(
                title="Oracle listener unavailable", summary="Application cannot connect to Oracle.",
                category="database_connectivity", severity=Severity.high, severity_rationale="prod outage",
                error_codes=["ORA-12541"], symptoms=["connection failures"], technologies=["Oracle Database"],
                services=["orders-api"], key_observations=[Finding(statement="ORA-12541 in logs", evidence_ids=["A1"])],
                missing_information=["listener.ora"],
            )
        if agent == AgentName.research_planner:
            return ResearchPlan(queries=[
                ResearchQuery(query=f"ORA-12541 TNS no listener round {n}", source="both"),
                ResearchQuery(query=f"oracle listener not running after restart {n}", source="knowledge_base"),
            ])
        if agent == AgentName.root_cause_investigator:
            return RootCauseAnalysis(
                observed_facts=[Finding(statement="ORA-12541 repeated", evidence_ids=["A1", "ZZ9"])],
                probable_causes=[ProbableCause(title="Listener not running", description="lsnr down",
                                               reasoning="ORA-12541 means no listener", likelihood="most_likely",
                                               evidence_ids=["A1", "K1"])],
                evidence_gaps=["listener status output"],
            )
        if agent == AgentName.remediation_agent:
            return RemediationPlan(
                diagnostic_steps=[ActionStep(title="Check listener", description="status",
                                             command="lsnrctl status password=hunter2", risk="low")],
                remediation_steps=[ActionStep(title="Start listener", description="start", command="lsnrctl start",
                                              risk="medium", expected_outcome="listener up")],
                verification_steps=[ActionStep(title="tnsping", description="verify", command="tnsping <alias>")],
                rollback_steps=[ActionStep(title="Stop listener", description="undo", command="lsnrctl stop")],
                risks=["brief connection drops"],
            )
        if agent == AgentName.evaluation_agent:
            idx = min(n - 1, len(self.sufficiency_sequence) - 1)
            suff = self.sufficiency_sequence[idx]
            return EvaluationResult(sufficiency=suff, rationale=f"round {n}: {suff}",
                                    needs_more_research=suff != "sufficient",
                                    feedback_for_planner="find listener startup docs",
                                    suggested_queries=["oracle listener autostart"])
        if agent == AgentName.report_builder:
            return ReportNarrative(title="Oracle listener down", summary="The listener is not running [A1][K1].",
                                   remaining_uncertainty=["why it stopped"])
        raise AssertionError(f"unexpected agent {agent}")


class FakeTavily:
    configured = True

    def __init__(self) -> None:
        self.queries: list[str] = []

    async def search(self, query: str, max_results: int | None = None) -> list[WebResult]:
        self.queries.append(query)
        return [WebResult(title="Oracle docs: ORA-12541", url="https://docs.oracle.com/ora-12541",
                          content="ORA-12541: TNS:no listener. Cause: The connection request could not be "
                                  "completed because the listener is not running. Action: start the listener.",
                          score=0.9, official=True, query=query)]

    async def extract(self, urls: list[str]) -> dict[str, str]:
        return {}

    async def validate(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None

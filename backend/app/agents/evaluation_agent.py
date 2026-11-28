"""Evaluation Agent: checks coverage, contradictions, relevance and completeness; requests more research."""

from __future__ import annotations

from app.agents.common import SECURITY_RULES, bullet, dedupe_strings
from app.agents.llm import StructuredLLM
from app.agents.schemas import EvaluationResult, IncidentAnalysis, RemediationPlan, RootCauseAnalysis
from app.models.enums import AgentName
from app.schemas.report import Evidence

SYSTEM = f"""You are the Evaluation Agent in IncidentPilot, a critical reviewer.
Judge whether the investigation is evidence-backed and complete enough to hand to an operator:
- evidence coverage: is each probable cause supported by cited evidence that actually says so?
- contradictions between evidence, causes and remediation;
- relevance: is retrieved evidence about the same technology/error, or off-topic?
- completeness: diagnostics, remediation, verification and rollback present and consistent?
sufficiency: "sufficient" (well supported), "partial" (usable but gaps) or "insufficient".
Set needs_more_research=true only if additional documentation research (not more user data) would
plausibly close the gaps; then give concrete feedback_for_planner and suggested_queries.
If the gaps can only be closed by the user (e.g. missing logs), set needs_more_research=false.

{SECURITY_RULES}"""


def build_prompt(analysis: IncidentAnalysis, evidence: list[Evidence], root_cause: RootCauseAnalysis,
                 remediation: RemediationPlan, iteration: int, max_iterations: int) -> str:
    ev_lines = "\n".join(f"- {e.id} [{e.source_type}] {e.title}: {e.excerpt[:300]}" for e in evidence) or "(none)"
    causes = "\n".join(
        f"- [{c.likelihood}] {c.title} -> evidence {', '.join(c.evidence_ids) or 'NONE'}: {c.reasoning[:400]}"
        for c in root_cause.probable_causes
    ) or "(no probable causes)"
    return f"""Incident: {analysis.title}
Error codes: {", ".join(analysis.error_codes) or "(none)"} | Technologies: {", ".join(analysis.technologies) or "(unknown)"}
Research round {iteration} of at most {max_iterations}.

Evidence (truncated):
{ev_lines}

Probable causes:
{causes}
Alternative explanations: {len(root_cause.alternative_explanations)}
Evidence gaps reported by investigator:
{bullet(root_cause.evidence_gaps)}
Remediation: {len(remediation.diagnostic_steps)} diagnostics, {len(remediation.remediation_steps)} fixes,
{len(remediation.verification_steps)} verification, {len(remediation.rollback_steps)} rollback steps.

Evaluate the investigation."""


def postprocess(result: EvaluationResult, root_cause: RootCauseAnalysis, evidence: list[Evidence]) -> EvaluationResult:
    research_evidence = [e for e in evidence if e.source_type != "attachment"]
    if not root_cause.probable_causes:
        result.sufficiency = "insufficient"
    elif result.sufficiency == "sufficient" and not any(c.evidence_ids for c in root_cause.probable_causes):
        result.sufficiency = "partial"
        result.completeness_gaps.append("Probable causes are not linked to any cited evidence")
    if result.sufficiency == "sufficient":
        result.needs_more_research = False
    if not research_evidence and result.sufficiency != "sufficient":
        result.needs_more_research = True
    result.suggested_queries = dedupe_strings(result.suggested_queries, limit=5)
    return result


async def run(llm: StructuredLLM, analysis: IncidentAnalysis, evidence: list[Evidence],
              root_cause: RootCauseAnalysis, remediation: RemediationPlan, iteration: int,
              max_iterations: int) -> EvaluationResult:
    result = await llm.generate(
        AgentName.evaluation_agent, SYSTEM,
        build_prompt(analysis, evidence, root_cause, remediation, iteration, max_iterations), EvaluationResult,
    )
    return postprocess(result, root_cause, evidence)

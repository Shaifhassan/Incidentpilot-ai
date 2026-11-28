"""Root Cause Investigator: correlates evidence, separates symptoms from causes, cites evidence."""

from __future__ import annotations

from app.agents.common import SECURITY_RULES, bullet, dedupe_strings, format_evidence, valid_ids
from app.agents.llm import StructuredLLM
from app.agents.schemas import IncidentAnalysis, RootCauseAnalysis
from app.models.enums import AgentName
from app.schemas.report import Evidence

SYSTEM = f"""You are the Root Cause Investigator in IncidentPilot, a senior SRE.
Correlate the evidence across logs, services and documentation:
- Build the causal chain. Distinguish SYMPTOMS (e.g. HTTP 502 at the gateway) from probable CAUSES
  (e.g. upstream container OOM-killed). Note which service failed first when timestamps allow.
- observed_facts: only what is directly visible in the evidence, each with evidence_ids.
- inferences: conclusions you draw, each with the evidence_ids that support them.
- probable_causes: ranked; likelihood is qualitative (most_likely / plausible / less_likely). At most one
  most_likely unless evidence is genuinely ambiguous.
- alternative_explanations: credible competing hypotheses and why they are less likely.
- evidence_gaps: what evidence would confirm or refute the leading hypothesis.
Use only the evidence ids provided. If evidence is weak, say so.

{SECURITY_RULES}"""

_ORDER = {"most_likely": 0, "plausible": 1, "less_likely": 2}


def build_prompt(analysis: IncidentAnalysis, attachments: list[Evidence], evidence: list[Evidence],
                 excerpt_chars: int) -> str:
    return f"""Incident: {analysis.title}
Summary: {analysis.summary}
Error codes: {", ".join(analysis.error_codes) or "(none)"}
Technologies: {", ".join(analysis.technologies) or "(unknown)"} | Services: {", ".join(analysis.services) or "(unknown)"}
Symptoms:
{bullet(analysis.symptoms)}

Attachment digests:
{format_evidence(attachments, max_chars=excerpt_chars * 4)}

Retrieved research evidence:
{format_evidence(evidence, max_chars=excerpt_chars)}

Produce the root cause analysis."""


async def run(llm: StructuredLLM, analysis: IncidentAnalysis, attachments: list[Evidence], evidence: list[Evidence],
              excerpt_chars: int = 1500) -> RootCauseAnalysis:
    result = await llm.generate(
        AgentName.root_cause_investigator, SYSTEM, build_prompt(analysis, attachments, evidence, excerpt_chars),
        RootCauseAnalysis,
    )
    return postprocess(result, {e.id for e in [*attachments, *evidence]})


def postprocess(result: RootCauseAnalysis, known: set[str]) -> RootCauseAnalysis:
    for group in (result.observed_facts, result.inferences):
        for finding in group:
            finding.evidence_ids = valid_ids(finding.evidence_ids, known)
    for cause in result.probable_causes:
        cause.evidence_ids = valid_ids(cause.evidence_ids, known)
    for alt in result.alternative_explanations:
        alt.evidence_ids = valid_ids(alt.evidence_ids, known)
    result.probable_causes.sort(key=lambda c: _ORDER.get(c.likelihood, 3))
    result.probable_causes = result.probable_causes[:5]
    result.alternative_explanations = result.alternative_explanations[:5]
    result.evidence_gaps = dedupe_strings(result.evidence_gaps, limit=10)
    return result

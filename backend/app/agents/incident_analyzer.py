"""Incident Analyzer: extracts codes, symptoms, technologies, services, severity and missing info."""

from __future__ import annotations

from app.agents.common import SECURITY_RULES, dedupe_strings, untrusted, valid_ids
from app.agents.llm import StructuredLLM
from app.agents.schemas import IncidentAnalysis
from app.models.enums import AgentName
from app.rag.error_codes import extract_error_codes
from app.schemas.report import Evidence

SYSTEM = f"""You are the Incident Analyzer in IncidentPilot, a production incident investigation team.
Analyse the incident description and attachment digests. Extract exact error codes, symptoms, affected
technologies and services, and assess severity:
- critical: full outage / data loss risk / security breach in production
- high: major functionality degraded for many users
- medium: partial degradation or a workaround exists
- low: minor issue, single user, or non-production
- unknown: not enough information
List concrete missing information that would help the investigation (versions, timestamps, config, metrics).
If prior conversation context shows this message is a question about an earlier investigation, set
is_follow_up=true and restate the question in follow_up_question.

{SECURITY_RULES}"""


def build_prompt(message: str, attachments: list[Evidence], context: str) -> str:
    parts = []
    if context:
        parts.append(untrusted("conversation_context", context))
    parts.append(untrusted("incident_description", message))
    for att in attachments:
        parts.append(untrusted("attachment", att.excerpt, id=att.id, filename=att.title))
    if not attachments:
        parts.append("(no attachments)")
    return "\n\n".join(parts) + "\n\nProduce the incident analysis."


async def run(llm: StructuredLLM, message: str, attachments: list[Evidence], context: str = "") -> IncidentAnalysis:
    analysis = await llm.generate(
        AgentName.incident_analyzer, SYSTEM, build_prompt(message, attachments, context), IncidentAnalysis
    )
    return postprocess(analysis, message, attachments)


def postprocess(analysis: IncidentAnalysis, message: str, attachments: list[Evidence]) -> IncidentAnalysis:
    known = {a.id for a in attachments}
    detected = extract_error_codes(message + "\n" + "\n".join(a.excerpt for a in attachments))
    analysis.error_codes = dedupe_strings([*analysis.error_codes, *detected], limit=25)
    analysis.symptoms = dedupe_strings(analysis.symptoms, limit=15)
    analysis.technologies = dedupe_strings(analysis.technologies, limit=12)
    analysis.services = dedupe_strings(analysis.services, limit=12)
    analysis.missing_information = dedupe_strings(analysis.missing_information, limit=10)
    for finding in analysis.key_observations:
        finding.evidence_ids = valid_ids(finding.evidence_ids, known)
    analysis.title = (analysis.title or "Incident investigation").strip()[:200]
    return analysis

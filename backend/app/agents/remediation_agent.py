"""Remediation Agent: diagnostics, recovery cookbook, risks, verification and rollback guidance."""

from __future__ import annotations

from app.agents.common import SECURITY_RULES, bullet, dedupe_strings, format_evidence
from app.agents.llm import StructuredLLM
from app.agents.schemas import IncidentAnalysis, RemediationPlan, RootCauseAnalysis
from app.core.redaction import redact_text
from app.models.enums import AgentName
from app.schemas.report import ActionStep, Evidence

SYSTEM = f"""You are the Remediation Agent in IncidentPilot.
Prepare a safe, ordered recovery cookbook for a human operator:
- diagnostic_steps: read-only checks that confirm the probable cause first.
- remediation_steps: minimal-blast-radius fixes, ordered; each with title, description, optional command,
  risk (low/medium/high) and expected_outcome.
- verification_steps: how to prove recovery (metrics, health checks, log lines that should disappear).
- rollback_steps: how to undo each risky change.
- risks: side effects, data-loss or availability risks, prerequisites (backups, maintenance windows).
Prefer read-only diagnostics before changes. Commands must use placeholders like <service>, <host>, never
real secrets. Commands are suggestions only and are never executed automatically.

{SECURITY_RULES}"""


def build_prompt(analysis: IncidentAnalysis, root_cause: RootCauseAnalysis, evidence: list[Evidence],
                 excerpt_chars: int) -> str:
    causes = "\n".join(
        f"- [{c.likelihood}] {c.title}: {c.description} (evidence: {', '.join(c.evidence_ids) or 'none'})"
        for c in root_cause.probable_causes
    ) or "(no probable cause identified)"
    return f"""Incident: {analysis.title} | severity: {analysis.severity}
Technologies: {", ".join(analysis.technologies) or "(unknown)"} | Services: {", ".join(analysis.services) or "(unknown)"}
Error codes: {", ".join(analysis.error_codes) or "(none)"}
Probable causes:
{causes}
Evidence gaps:
{bullet(root_cause.evidence_gaps)}

Reference evidence:
{format_evidence(evidence, max_chars=excerpt_chars)}

Produce the remediation plan."""


def _clean_steps(steps: list[ActionStep], limit: int) -> list[ActionStep]:
    out = []
    for step in steps[:limit]:
        step.requires_human_approval = True
        if step.command:
            step.command = redact_text(step.command.strip())[:1000] or None
        out.append(step)
    return out


def postprocess(plan: RemediationPlan) -> RemediationPlan:
    plan.diagnostic_steps = _clean_steps(plan.diagnostic_steps, 10)
    plan.remediation_steps = _clean_steps(plan.remediation_steps, 12)
    plan.verification_steps = _clean_steps(plan.verification_steps, 8)
    plan.rollback_steps = _clean_steps(plan.rollback_steps, 8)
    plan.risks = dedupe_strings(plan.risks, limit=10)
    return plan


async def run(llm: StructuredLLM, analysis: IncidentAnalysis, root_cause: RootCauseAnalysis,
              evidence: list[Evidence], excerpt_chars: int = 1000) -> RemediationPlan:
    plan = await llm.generate(
        AgentName.remediation_agent, SYSTEM, build_prompt(analysis, root_cause, evidence, excerpt_chars),
        RemediationPlan,
    )
    return postprocess(plan)

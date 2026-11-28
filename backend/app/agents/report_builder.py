"""Report Builder: an LLM narrative plus deterministic assembly of the structured, cited report."""

from __future__ import annotations

import re
from datetime import datetime

from app.agents.common import SECURITY_RULES, bullet, dedupe_strings, valid_ids
from app.agents.llm import StructuredLLM
from app.agents.schemas import (
    EvaluationResult,
    IncidentAnalysis,
    RemediationPlan,
    ReportNarrative,
    RootCauseAnalysis,
)
from app.core.timeutil import utcnow
from app.models.enums import AgentName
from app.schemas.report import ActionStep, Citation, Evidence, EvidenceSufficiency, IncidentReport

SYSTEM = f"""You are the Report Builder in IncidentPilot.
Write the final incident report narrative for engineers and incident managers:
- title: specific and short.
- summary: 3-6 sentences: what happened, the most likely cause, the recommended recovery, and how
  certain we are (qualitatively). Cite evidence ids in brackets, e.g. [A1][K2].
- remaining_uncertainty: what is still unknown or assumed.
- missing_information: what the user should provide to improve the analysis.
- follow_up_answer: ONLY when the user asked a follow-up question; answer it directly and concisely.

{SECURITY_RULES}"""

_CITE = re.compile(r"\[([AKW]\d+)(?::[^\]]*)?\]")


def build_prompt(message: str, analysis: IncidentAnalysis, root_cause: RootCauseAnalysis,
                 remediation: RemediationPlan, evaluation: EvaluationResult, limitations: list[str]) -> str:
    causes = "\n".join(
        f"- [{c.likelihood}] {c.title}: {c.description} (evidence {', '.join(c.evidence_ids) or 'none'})"
        for c in root_cause.probable_causes
    ) or "(none identified)"
    steps = "\n".join(f"- {s.title} (risk {s.risk})" for s in remediation.remediation_steps) or "(none)"
    follow = analysis.follow_up_question if analysis.is_follow_up else None
    return f"""User message (data): {message[:1500]}
Follow-up question: {follow or "(not a follow-up)"}
Analyzer title: {analysis.title} | severity {analysis.severity} | category {analysis.category}
Analyzer summary: {analysis.summary}
Probable causes:
{causes}
Remediation steps:
{steps}
Evaluation: {evaluation.sufficiency} - {evaluation.rationale}
Known limitations:
{bullet(limitations)}
Missing information noted so far:
{bullet(analysis.missing_information + root_cause.evidence_gaps)}

Write the report narrative."""


async def run(llm: StructuredLLM, message: str, analysis: IncidentAnalysis, root_cause: RootCauseAnalysis,
              remediation: RemediationPlan, evaluation: EvaluationResult, limitations: list[str]) -> ReportNarrative:
    return await llm.generate(
        AgentName.report_builder, SYSTEM,
        build_prompt(message, analysis, root_cause, remediation, evaluation, limitations), ReportNarrative,
    )


def assemble(
    *,
    investigation_id: str,
    narrative: ReportNarrative,
    analysis: IncidentAnalysis,
    root_cause: RootCauseAnalysis,
    remediation: RemediationPlan,
    evaluation: EvaluationResult,
    attachments: list[Evidence],
    evidence: list[Evidence],
    limitations: list[str],
    iteration_count: int,
    research_queries: list[str],
    duration_seconds: float,
    generated_at: datetime | None = None,
) -> IncidentReport:
    all_evidence = [*attachments, *evidence]
    known = {e.id for e in all_evidence}
    cited: list[str] = []
    for finding in [*root_cause.observed_facts, *root_cause.inferences, *analysis.key_observations]:
        cited.extend(finding.evidence_ids)
    for cause in root_cause.probable_causes:
        cited.extend(cause.evidence_ids)
    for alt in root_cause.alternative_explanations:
        cited.extend(alt.evidence_ids)
    cited.extend(_CITE.findall(narrative.summary or ""))
    cited = valid_ids(cited, known)
    if not cited:
        cited = [e.id for e in all_evidence]
    by_id = {e.id: e for e in all_evidence}
    citations = [
        Citation(id=i, title=by_id[i].title, source_type=by_id[i].source_type, url=by_id[i].url,
                 document_id=by_id[i].document_id)
        for i in cited
    ]
    observed = root_cause.observed_facts or analysis.key_observations
    report = IncidentReport(
        investigation_id=investigation_id,
        title=(narrative.title or analysis.title)[:300],
        summary=narrative.summary or analysis.summary,
        severity=analysis.severity,
        severity_rationale=analysis.severity_rationale,
        category=analysis.category,
        affected_technologies=analysis.technologies,
        affected_services=analysis.services,
        symptoms=analysis.symptoms,
        error_codes=analysis.error_codes,
        observed_facts=observed,
        inferences=root_cause.inferences,
        probable_causes=root_cause.probable_causes,
        alternative_explanations=root_cause.alternative_explanations,
        evidence=all_evidence,
        diagnostic_steps=remediation.diagnostic_steps,
        remediation_steps=remediation.remediation_steps,
        verification_steps=remediation.verification_steps,
        rollback_steps=remediation.rollback_steps,
        risks=remediation.risks,
        citations=citations,
        missing_information=dedupe_strings(
            [*narrative.missing_information, *analysis.missing_information, *root_cause.evidence_gaps], limit=12
        ),
        remaining_uncertainty=dedupe_strings(narrative.remaining_uncertainty, limit=10),
        limitations=dedupe_strings(limitations, limit=10),
        evidence_sufficiency=EvidenceSufficiency(
            status=evaluation.sufficiency,
            rationale=evaluation.rationale,
            gaps=dedupe_strings([*evaluation.completeness_gaps, *evaluation.contradictions], limit=10),
        ),
        follow_up_answer=narrative.follow_up_answer if analysis.is_follow_up else None,
        iteration_count=iteration_count,
        research_queries=research_queries,
        duration_seconds=round(duration_seconds, 2),
        generated_at=generated_at or utcnow(),
    )
    report.markdown = render_markdown(report)
    return report


def _steps_md(title: str, steps: list[ActionStep]) -> list[str]:
    if not steps:
        return []
    out = [f"## {title}", ""]
    for i, step in enumerate(steps, 1):
        out.append(f"{i}. **{step.title}** (risk: {step.risk})  ")
        out.append(f"   {step.description}")
        if step.command:
            out.append("   ```bash")
            out.extend(f"   {line}" for line in step.command.splitlines())
            out.append("   ```")
        if step.expected_outcome:
            out.append(f"   _Expected:_ {step.expected_outcome}")
    out.append("")
    return out


def _list_md(title: str, items: list[str]) -> list[str]:
    return [f"## {title}", "", *[f"- {i}" for i in items], ""] if items else []


def render_markdown(r: IncidentReport) -> str:
    lines = [f"# {r.title}", ""]
    if r.follow_up_answer:
        lines += ["## Answer", "", r.follow_up_answer, ""]
    lines += [
        f"**Severity:** {r.severity.value} · **Category:** {r.category} · "
        f"**Evidence:** {r.evidence_sufficiency.status} · **Research rounds:** {r.iteration_count}",
        "",
        "## Summary",
        "",
        r.summary,
        "",
    ]
    meta = []
    if r.affected_technologies:
        meta.append(f"- **Technologies:** {', '.join(r.affected_technologies)}")
    if r.affected_services:
        meta.append(f"- **Services:** {', '.join(r.affected_services)}")
    if r.error_codes:
        meta.append(f"- **Error codes:** {', '.join(f'`{c}`' for c in r.error_codes)}")
    if meta:
        lines += ["## Scope", "", *meta, ""]
    lines += _list_md("Symptoms", r.symptoms)
    if r.observed_facts:
        lines += ["## Observed facts", ""]
        lines += [f"- {f.statement} {''.join(f'[{i}]' for i in f.evidence_ids)}" for f in r.observed_facts]
        lines.append("")
    if r.inferences:
        lines += ["## Inferences", ""]
        lines += [f"- {f.statement} {''.join(f'[{i}]' for i in f.evidence_ids)}" for f in r.inferences]
        lines.append("")
    if r.probable_causes:
        lines += ["## Probable causes", ""]
        for c in r.probable_causes:
            refs = "".join(f"[{i}]" for i in c.evidence_ids)
            lines.append(f"- **{c.title}** _({c.likelihood.replace('_', ' ')})_ {refs}  ")
            lines.append(f"  {c.description}  ")
            lines.append(f"  _Reasoning:_ {c.reasoning}")
        lines.append("")
    if r.alternative_explanations:
        lines += ["## Alternative explanations", ""]
        for a in r.alternative_explanations:
            lines.append(f"- **{a.title}**: {a.description} _Less likely because:_ {a.why_less_likely}")
        lines.append("")
    lines += _steps_md("Diagnostic steps", r.diagnostic_steps)
    lines += _steps_md("Remediation steps", r.remediation_steps)
    lines += _steps_md("Verification", r.verification_steps)
    lines += _steps_md("Rollback", r.rollback_steps)
    lines += _list_md("Risks", r.risks)
    lines += _list_md("Remaining uncertainty", r.remaining_uncertainty)
    lines += _list_md("Missing information", r.missing_information)
    lines += _list_md("Limitations", r.limitations)
    if r.citations:
        lines += ["## Citations", ""]
        for c in r.citations:
            target = f" - {c.url}" if c.url else ""
            lines.append(f"- [{c.id}] {c.title} ({c.source_type}){target}")
        lines.append("")
    lines.append("> Commands are suggestions for human review and are never executed automatically.")
    return "\n".join(lines)

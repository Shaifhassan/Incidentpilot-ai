"""Research Planner: targeted multi-query plans, source routing, feedback-driven refinement."""

from __future__ import annotations

from app.agents.common import SECURITY_RULES, bullet, dedupe_strings
from app.agents.llm import StructuredLLM
from app.agents.schemas import IncidentAnalysis, ResearchPlan, ResearchQuery
from app.core.redaction import sanitize_search_query
from app.models.enums import AgentName
from app.rag.deduplication import jaccard, normalize

SYSTEM = f"""You are the Research Planner in IncidentPilot.
Create 2-5 targeted research queries that will find documentation explaining the probable causes and the
fixes for this incident. Mix exact-error-code queries (e.g. "ORA-12541 TNS no listener") with
symptom/mechanism queries (e.g. "oracle listener not started after reboot").
For each query choose the source: "knowledge_base" (internal runbooks and curated references), "web"
(public official documentation) or "both".
Queries leave the company: they must be generic and must NOT contain hostnames, IP addresses, usernames,
customer names, credentials, file paths or raw log lines.
Never repeat a previously used query; when feedback from the evaluator is provided, target its gaps.

{SECURITY_RULES}"""


def build_prompt(analysis: IncidentAnalysis, previous: list[str], feedback: str | None, web_available: bool,
                 max_queries: int) -> str:
    return f"""Incident: {analysis.title}
Category: {analysis.category}
Summary: {analysis.summary}
Error codes: {", ".join(analysis.error_codes) or "(none)"}
Technologies: {", ".join(analysis.technologies) or "(unknown)"}
Services: {", ".join(analysis.services) or "(unknown)"}
Symptoms:
{bullet(analysis.symptoms)}

Previously used queries (do not repeat):
{bullet(previous)}

Evaluator feedback: {feedback or "(first research round)"}
Web research available: {"yes" if web_available else "no - use knowledge_base only"}
Return at most {max_queries} queries."""


def _is_repeat(query: str, previous: list[str]) -> bool:
    norm = normalize(query)
    words = set(norm.split())
    for prev in previous:
        p = normalize(prev)
        if norm == p or jaccard(words, set(p.split())) >= 0.8:
            return True
    return False


def fallback_queries(analysis: IncidentAnalysis) -> list[ResearchQuery]:
    tech = " ".join(analysis.technologies[:2])
    candidates = [f"{code} {tech}".strip() for code in analysis.error_codes[:3]]
    candidates += [f"{tech} {s}".strip() for s in analysis.symptoms[:2]]
    if not candidates:
        candidates = [analysis.title]
    return [ResearchQuery(query=q, source="both", purpose="deterministic fallback") for q in candidates]


def postprocess(plan: ResearchPlan, analysis: IncidentAnalysis, previous: list[str], web_available: bool,
                max_queries: int) -> ResearchPlan:
    queries: list[ResearchQuery] = []
    used = list(previous)
    candidates = plan.queries or ([] if previous else fallback_queries(analysis))
    for item in candidates:
        safe = sanitize_search_query(item.query)
        if len(safe) < 3 or _is_repeat(safe, used):
            continue
        source = item.source if web_available else "knowledge_base"
        queries.append(ResearchQuery(query=safe, source=source, purpose=item.purpose[:300]))
        used.append(safe)
        if len(queries) >= max_queries:
            break
    plan.queries = queries
    return plan


async def run(llm: StructuredLLM, analysis: IncidentAnalysis, previous: list[str], feedback: str | None,
              web_available: bool, max_queries: int, suggested: list[str] | None = None) -> ResearchPlan:
    prompt = build_prompt(analysis, previous, feedback, web_available, max_queries)
    if suggested:
        prompt += "\nEvaluator suggested queries (refine, do not copy blindly):\n" + bullet(dedupe_strings(suggested))
    plan = await llm.generate(AgentName.research_planner, SYSTEM, prompt, ResearchPlan)
    return postprocess(plan, analysis, previous, web_available, max_queries)

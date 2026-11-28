"""LangGraph investigation workflow.

START -> incident_analyzer -> research_planner -> (kb_research || web_research) -> merge_evidence
      -> deduplicate_evidence -> rerank_evidence -> root_cause_investigator -> remediation_agent
      -> evaluation_agent -> [sufficient | exhausted] report_builder -> persist -> END
                             [insufficient]           research_planner (with feedback)
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.agents import (
    evaluation_agent,
    incident_analyzer,
    remediation_agent,
    report_builder,
    research_planner,
    root_cause_investigator,
)
from app.core.errors import ProviderError
from app.core.timeutil import utcnow
from app.graph.routing import research_exhausted, route_after_evaluation
from app.graph.state import GraphContext, InvestigationCancelled, InvestigationState
from app.models.enums import AgentName
from app.rag.deduplication import deduplicate, normalize_url
from app.rag.fusion import reciprocal_rank_fusion
from app.rag.store import SearchFilter
from app.schemas.report import Evidence

logger = logging.getLogger("incidentpilot.graph")

NodeFn = Callable[[InvestigationState, Runtime[GraphContext]], Awaitable[dict[str, Any]]]

AGENT_LABELS = {
    AgentName.incident_analyzer: "Analyzing incident description and attachments",
    AgentName.research_planner: "Planning targeted research",
    AgentName.root_cause_investigator: "Correlating evidence to identify probable root causes",
    AgentName.remediation_agent: "Preparing diagnostics, recovery, verification and rollback steps",
    AgentName.evaluation_agent: "Evaluating evidence coverage and completeness",
    AgentName.report_builder: "Building the final incident report",
}


def _check_cancel(ctx: GraphContext) -> None:
    if ctx.is_cancelled():
        raise InvestigationCancelled()


def agent_node(agent: AgentName, fn: NodeFn) -> NodeFn:
    async def wrapper(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
        ctx = runtime.context
        _check_cancel(ctx)
        started = time.perf_counter()
        await ctx.emit("agent.started", AGENT_LABELS[agent], agent=agent.value,
                       metadata={"iteration": state.get("iteration", 1)})
        update = await fn(state, runtime)
        _check_cancel(ctx)
        await ctx.emit("agent.completed", f"{agent.value.replace('_', ' ').title()} finished", agent=agent.value,
                       metadata={"iteration": state.get("iteration", 1),
                                 "duration_ms": int((time.perf_counter() - started) * 1000),
                                 **_summary_metadata(agent, update)})
        return update

    wrapper.__name__ = agent.value
    return wrapper


def _summary_metadata(agent: AgentName, update: dict[str, Any]) -> dict[str, Any]:
    """Public, non-sensitive outcome summary for the agent.completed event."""
    if agent == AgentName.incident_analyzer and (a := update.get("analysis")):
        return {"severity": a.severity.value, "category": a.category, "error_codes": a.error_codes[:10],
                "technologies": a.technologies[:10]}
    if agent == AgentName.research_planner and (p := update.get("plan")):
        return {"query_count": len(p.queries)}
    if agent == AgentName.root_cause_investigator and (r := update.get("root_cause")):
        return {"probable_causes": [c.title for c in r.probable_causes[:3]]}
    if agent == AgentName.remediation_agent and (m := update.get("remediation")):
        return {"remediation_steps": len(m.remediation_steps), "diagnostic_steps": len(m.diagnostic_steps)}
    if agent == AgentName.evaluation_agent and (e := update.get("evaluation")):
        return {"sufficiency": e.sufficiency, "needs_more_research": e.needs_more_research}
    return {}


# ----------------------------------------------------------------------------- agent nodes
async def analyze(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    analysis = await incident_analyzer.run(
        ctx.llm, state["message"], state.get("attachments", []), state.get("conversation_context", "")
    )
    return {"analysis": analysis, "iteration": 1, "previous_queries": [], "evidence": [], "limitations": []}


async def plan_research(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    iteration = state.get("iteration", 1)
    feedback = None
    suggested: list[str] = []
    evaluation = state.get("evaluation")
    if evaluation is not None:  # retry round
        iteration += 1
        feedback = evaluation.feedback_for_planner or evaluation.rationale
        suggested = evaluation.suggested_queries
        await ctx.emit("research.retry", f"Evidence {evaluation.sufficiency}; starting research round {iteration}",
                       agent=AgentName.research_planner.value,
                       metadata={"iteration": iteration, "max_rounds": ctx.max_research_retries + 1,
                                 "reason": evaluation.sufficiency})
    web_available = bool(ctx.web_enabled and ctx.web is not None)
    plan = await research_planner.run(
        ctx.llm, state["analysis"], state.get("previous_queries", []), feedback, web_available,
        ctx.settings.rag_max_queries, suggested,
    )
    await ctx.emit("research.started", f"Research round {iteration}: {len(plan.queries)} queries",
                   agent=AgentName.research_planner.value,
                   metadata={"iteration": iteration, "query_count": len(plan.queries)})
    for q in plan.queries:
        await ctx.emit("research.query.generated", q.query, agent=AgentName.research_planner.value,
                       metadata={"iteration": iteration, "query": q.query, "source": q.source})
    return {
        "plan": plan,
        "iteration": iteration,
        "previous_queries": [*state.get("previous_queries", []), *[q.query for q in plan.queries]],
        "kb_results": [],
        "web_results": [],
    }


async def investigate(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    rc = await root_cause_investigator.run(
        ctx.llm, state["analysis"], state.get("attachments", []), state.get("evidence", []),
        ctx.settings.evidence_excerpt_chars,
    )
    return {"root_cause": rc}


async def remediate(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    plan = await remediation_agent.run(
        ctx.llm, state["analysis"], state["root_cause"], state.get("evidence", []),
        min(1000, ctx.settings.evidence_excerpt_chars),
    )
    return {"remediation": plan}


async def evaluate(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    all_evidence = [*state.get("attachments", []), *state.get("evidence", [])]
    result = await evaluation_agent.run(
        ctx.llm, state["analysis"], all_evidence, state["root_cause"], state["remediation"],
        state.get("iteration", 1), ctx.max_research_retries + 1,
    )
    exhausted = research_exhausted(state, ctx.max_research_retries)
    decision = route_after_evaluation({**state, "evaluation": result}, ctx.max_research_retries)
    await ctx.emit(
        "evaluation.completed",
        f"Evidence {result.sufficiency}" + ("; researching further" if decision == "research_planner" else ""),
        agent=AgentName.evaluation_agent.value,
        metadata={"iteration": state.get("iteration", 1), "sufficiency": result.sufficiency,
                  "needs_more_research": result.needs_more_research, "research_exhausted": exhausted,
                  "decision": decision},
    )
    return {"evaluation": result}


async def build_report(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    evaluation = state["evaluation"]
    limitations = list(state.get("limitations", []))
    if not (ctx.web_enabled and ctx.web is not None):
        limitations.append("Web research was not available for this investigation.")
    if not any(e.source_type == "knowledge_base" for e in state.get("evidence", [])):
        limitations.append("No sufficiently relevant knowledge-base documents were found.")
    if evaluation.sufficiency != "sufficient" and research_exhausted(state, ctx.max_research_retries):
        limitations.append(
            f"Research attempts exhausted after {state.get('iteration', 1)} round(s); this is the best "
            "evidence-backed assessment available. Provide the missing information to improve it."
        )
    if not state.get("attachments"):
        limitations.append("No logs or reports were attached; conclusions rely on the description only.")
    narrative = await report_builder.run(
        ctx.llm, state["message"], state["analysis"], state["root_cause"], state["remediation"], evaluation,
        limitations,
    )
    report = report_builder.assemble(
        investigation_id=state["investigation_id"],
        narrative=narrative,
        analysis=state["analysis"],
        root_cause=state["root_cause"],
        remediation=state["remediation"],
        evaluation=evaluation,
        attachments=state.get("attachments", []),
        evidence=state.get("evidence", []),
        limitations=limitations,
        iteration_count=state.get("iteration", 1),
        research_queries=state.get("previous_queries", []),
        duration_seconds=time.monotonic() - state.get("started_monotonic", time.monotonic()),
    )
    return {"report": report, "limitations": limitations}


# --------------------------------------------------------------------------- research nodes
async def kb_research(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    _check_cancel(ctx)
    plan = state.get("plan")
    queries = [q.query for q in (plan.queries if plan else []) if q.source in ("knowledge_base", "both")]
    if not queries or ctx.retrieval is None:
        await ctx.emit("retrieval.completed", "Knowledge base: no queries", metadata={"source": "knowledge_base",
                       "results": 0, "iteration": state.get("iteration", 1)})
        return {"kb_results": []}
    analysis = state["analysis"]
    result = await ctx.retrieval.asearch(
        queries, SearchFilter(user_id=ctx.user_id), final_k=ctx.settings.rag_retrieval_top_k, rerank=False,
        extra_codes=analysis.error_codes[:10],
    )
    now = utcnow()
    items = [
        Evidence(
            id="", source_type="knowledge_base", title=c.title, excerpt=c.text, url=c.source_url or None,
            document_id=c.document_id, chunk_id=c.chunk_id, technology=c.technology or None,
            category=c.category or None, retrieved_at=now,
        )
        for c in result.chunks
    ]
    s = result.stats
    await ctx.emit(
        "retrieval.completed", f"Knowledge base returned {len(items)} candidate passages",
        metadata={"source": "knowledge_base", "iteration": state.get("iteration", 1), "results": len(items),
                  "vector_hits": s.vector_hits, "keyword_hits": s.keyword_hits, "code_hits": s.code_hits,
                  "duplicates_removed": s.duplicates_removed, "duration_ms": s.duration_ms},
    )
    return {"kb_results": items}


async def web_research(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    _check_cancel(ctx)
    plan = state.get("plan")
    queries = [q.query for q in (plan.queries if plan else []) if q.source in ("web", "both")]
    if not queries or not ctx.web_enabled or ctx.web is None:
        await ctx.emit("retrieval.completed", "Web research skipped",
                       metadata={"source": "web", "results": 0, "skipped": True,
                                 "iteration": state.get("iteration", 1)})
        return {"web_results": []}
    sem = asyncio.Semaphore(3)

    async def one(q: str):
        async with sem:
            try:
                return await ctx.web.search(q)
            except ProviderError as exc:
                logger.warning("web_search_failed", extra={"code": exc.code})
                return []

    batches = await asyncio.gather(*(one(q) for q in queries[:4]))
    results = [r for batch in batches for r in batch]
    extract_n = ctx.settings.tavily_extract_top_n
    extracted: dict[str, str] = {}
    official = [r.url for r in results if r.official][:extract_n]
    if official:
        try:
            extracted = await ctx.web.extract(official)
        except ProviderError:
            extracted = {}
    items = [
        Evidence(
            id="", source_type="web", title=r.title, excerpt=(extracted.get(r.url) or r.content)[:4000], url=r.url,
            retrieved_at=r.retrieved_at, official_source=r.official,
        )
        for r in results
        if r.content or extracted.get(r.url)
    ]
    await ctx.emit("retrieval.completed", f"Web research returned {len(items)} results",
                   metadata={"source": "web", "results": len(items), "extracted": len(extracted),
                             "official": sum(1 for i in items if i.official_source),
                             "iteration": state.get("iteration", 1)})
    return {"web_results": items}


def _evidence_key(e: Evidence) -> str | None:
    return e.chunk_id or normalize_url(e.url)


async def merge_evidence(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    _check_cancel(runtime.context)
    kb = state.get("kb_results", [])
    web = state.get("web_results", [])
    fresh: dict[str, Evidence] = {}
    order_lists: list[list[str]] = []
    for source in (kb, web):
        keys = []
        for i, e in enumerate(source):
            key = _evidence_key(e) or f"{e.source_type}:{i}:{hash(e.excerpt)}"
            fresh.setdefault(key, e)
            keys.append(key)
        order_lists.append(keys)
    fused = reciprocal_rank_fusion([lst for lst in order_lists if lst], k=runtime.context.settings.rag_rrf_k)
    new_items = sorted(fresh.items(), key=lambda kv: fused.get(kv[0], 0.0), reverse=True)
    candidates = [*state.get("evidence", []), *[e for _, e in new_items]]
    return {"candidates": candidates}


async def deduplicate_evidence(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    _check_cancel(runtime.context)
    kept, removed = deduplicate(
        state.get("candidates", []), key=_evidence_key, text=lambda e: e.excerpt,
        threshold=runtime.context.settings.rag_dedup_jaccard_threshold,
    )
    if removed:
        logger.debug("evidence_deduplicated", extra={"removed": removed})
    return {"candidates": kept}


async def rerank_evidence(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    _check_cancel(ctx)
    candidates = state.get("candidates", [])
    analysis = state["analysis"]
    plan = state.get("plan")
    queries = [q.query for q in (plan.queries if plan else [])][:4]
    queries.append(f"{analysis.title}. {' '.join(analysis.error_codes[:5])} {analysis.summary}"[:500])
    top_k = ctx.settings.investigation_evidence_top_k
    threshold = ctx.settings.rag_min_relevance_score
    started = time.perf_counter()
    if ctx.reranker is not None and candidates:
        texts = [f"{c.title}\n{c.excerpt}"[:2000] for c in candidates]

        def _score() -> list[float]:
            best = [0.0] * len(texts)
            for q in queries:
                for i, s in enumerate(ctx.reranker.score(q, texts)):
                    best[i] = max(best[i], s)
            return best

        scores = await asyncio.to_thread(_score)
        for c, s in zip(candidates, scores, strict=True):
            c.relevance_score = round(s, 4)
        ranked = sorted(candidates, key=lambda c: c.relevance_score or 0.0, reverse=True)
        filtered = [c for c in ranked if (c.relevance_score or 0.0) >= threshold]
    else:
        filtered = list(candidates)
    selected = filtered[:top_k]
    for e in selected:
        if not e.id:
            prefix = "K" if e.source_type == "knowledge_base" else "W"
            ctx.counters[prefix] += 1
            e.id = f"{prefix}{ctx.counters[prefix]}"
    await ctx.emit(
        "reranking.completed", f"Selected {len(selected)} evidence items from {len(candidates)} candidates",
        metadata={"iteration": state.get("iteration", 1), "candidates": len(candidates),
                  "selected": len(selected), "below_threshold": len(candidates) - len(filtered),
                  "reranker": getattr(ctx.reranker, "name", "none"),
                  "duration_ms": int((time.perf_counter() - started) * 1000),
                  "evidence": [{"id": e.id, "title": e.title[:120], "source_type": e.source_type,
                                "url": e.url, "relevance_score": e.relevance_score} for e in selected]},
    )
    return {"evidence": selected, "candidates": []}


async def persist(state: InvestigationState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
    ctx = runtime.context
    _check_cancel(ctx)
    if ctx.persist is not None:
        await ctx.persist(state["report"])
    return {}


# ------------------------------------------------------------------------------- assembly
def build_workflow(max_research_retries: int):
    graph = StateGraph(InvestigationState, context_schema=GraphContext)
    graph.add_node("incident_analyzer", agent_node(AgentName.incident_analyzer, analyze))
    graph.add_node("research_planner", agent_node(AgentName.research_planner, plan_research))
    graph.add_node("kb_research", kb_research)
    graph.add_node("web_research", web_research)
    graph.add_node("merge_evidence", merge_evidence)
    graph.add_node("deduplicate_evidence", deduplicate_evidence)
    graph.add_node("rerank_evidence", rerank_evidence)
    graph.add_node("root_cause_investigator", agent_node(AgentName.root_cause_investigator, investigate))
    graph.add_node("remediation_agent", agent_node(AgentName.remediation_agent, remediate))
    graph.add_node("evaluation_agent", agent_node(AgentName.evaluation_agent, evaluate))
    graph.add_node("report_builder", agent_node(AgentName.report_builder, build_report))
    graph.add_node("persist", persist)

    graph.add_edge(START, "incident_analyzer")
    graph.add_edge("incident_analyzer", "research_planner")
    graph.add_edge("research_planner", "kb_research")
    graph.add_edge("research_planner", "web_research")
    graph.add_edge(["kb_research", "web_research"], "merge_evidence")
    graph.add_edge("merge_evidence", "deduplicate_evidence")
    graph.add_edge("deduplicate_evidence", "rerank_evidence")
    graph.add_edge("rerank_evidence", "root_cause_investigator")
    graph.add_edge("root_cause_investigator", "remediation_agent")
    graph.add_edge("remediation_agent", "evaluation_agent")
    graph.add_conditional_edges(
        "evaluation_agent",
        partial(route_after_evaluation, max_retries=max_research_retries),
        {"report_builder": "report_builder", "research_planner": "research_planner"},
    )
    graph.add_edge("report_builder", "persist")
    graph.add_edge("persist", END)
    return graph.compile()


def recursion_limit(max_research_retries: int) -> int:
    return 10 + 9 * (max_research_retries + 1)


async def run_investigation_graph(initial: InvestigationState, ctx: GraphContext) -> InvestigationState:
    workflow = build_workflow(ctx.max_research_retries)
    state: InvestigationState = {"started_monotonic": time.monotonic(), **initial}
    return await workflow.ainvoke(
        state, context=ctx, config={"recursion_limit": recursion_limit(ctx.max_research_retries)}
    )

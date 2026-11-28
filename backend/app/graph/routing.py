"""Conditional routing after evaluation. Guarantees termination: at most 1 + max_retries rounds."""

from __future__ import annotations

from typing import Literal

from app.graph.state import InvestigationState

Route = Literal["report_builder", "research_planner"]


def research_exhausted(state: InvestigationState, max_retries: int) -> bool:
    return state.get("iteration", 1) - 1 >= max_retries


def route_after_evaluation(state: InvestigationState, max_retries: int) -> Route:
    evaluation = state.get("evaluation")
    if evaluation is None:
        return "report_builder"
    if evaluation.sufficiency == "sufficient" or not evaluation.needs_more_research:
        return "report_builder"
    if research_exhausted(state, max_retries):
        return "report_builder"
    plan = state.get("plan")
    if plan is not None and not plan.queries and state.get("iteration", 1) > 1:
        # The planner could not produce any new query last round; looping again would repeat work.
        return "report_builder"
    return "research_planner"

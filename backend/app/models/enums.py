from __future__ import annotations

from enum import StrEnum


class MessageRole(StrEnum):
    user = "user"
    assistant = "assistant"
    system = "system"


class InvestigationStatus(StrEnum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"

    @property
    def is_terminal(self) -> bool:
        return self in (InvestigationStatus.completed, InvestigationStatus.failed, InvestigationStatus.cancelled)


class Severity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    unknown = "unknown"


class AttachmentStatus(StrEnum):
    processed = "processed"
    failed = "failed"


class DocumentScope(StrEnum):
    system = "system"
    private = "private"


class IndexingStatus(StrEnum):
    pending = "pending"
    indexing = "indexing"
    indexed = "indexed"
    failed = "failed"


class DeliveryStatus(StrEnum):
    success = "success"
    failed = "failed"


class AgentName(StrEnum):
    incident_analyzer = "incident_analyzer"
    research_planner = "research_planner"
    root_cause_investigator = "root_cause_investigator"
    remediation_agent = "remediation_agent"
    evaluation_agent = "evaluation_agent"
    report_builder = "report_builder"


AGENT_TIERS: dict[AgentName, str] = {
    AgentName.incident_analyzer: "light",
    AgentName.research_planner: "light",
    AgentName.root_cause_investigator: "strong",
    AgentName.remediation_agent: "strong",
    AgentName.evaluation_agent: "strong",
    AgentName.report_builder: "light",
}

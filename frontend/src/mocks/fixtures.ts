import type { Schema } from "../api/services";
const now = () => new Date().toISOString();
export const demoUser = {
  id: "demo-user",
  email: "engineer@example.test",
  name: "Demo engineer",
  emailVerified: true,
  createdAt: now(),
  updatedAt: now(),
  image: null,
};
export const demoSettings: Schema<"SettingsOut"> = {
  default_model: "demo/structured",
  default_model_is_user_set: true,
  temperature: 0.1,
  max_output_tokens: 4096,
  timeout_seconds: 90,
  preferences: {},
  openrouter_key: { configured: true, hint: "…demo", validated_at: now() },
  tavily_key: { configured: false, hint: null, validated_at: null },
  updated_at: now(),
};
export const demoModels: Schema<"ModelCatalogOut"> = {
  items: [
    {
      id: "demo/structured",
      name: "Demo structured model",
      context_length: 128000,
      max_completion_tokens: 16000,
      prompt_price_per_token: "0",
      completion_price_per_token: "0",
      supports_tools: true,
      supports_structured_outputs: true,
      supports_response_format: true,
      input_modalities: ["text"],
      output_modalities: ["text"],
      is_free: true,
    },
    {
      id: "demo/strong",
      name: "Demo reasoning model",
      context_length: 200000,
      max_completion_tokens: 16000,
      prompt_price_per_token: "0",
      completion_price_per_token: "0",
      supports_tools: true,
      supports_structured_outputs: true,
      supports_response_format: true,
      input_modalities: ["text"],
      output_modalities: ["text"],
      is_free: true,
    },
  ],
  total: 2,
  recommended: {
    default: "demo/structured",
    light: "demo/structured",
    strong: "demo/strong",
  },
  source: "openrouter",
};
export const agentNames = [
  "incident_analyzer",
  "research_planner",
  "root_cause_investigator",
  "remediation_agent",
  "evaluation_agent",
  "report_builder",
] as const;
export const scenarioNames = [
  "Oracle connection failure",
  "Docker OOM",
  "Nginx gateway",
  "Cascading failure",
  "Insufficient evidence with retry",
];
export function makeReport(
  id: string,
  input: string,
): Schema<"IncidentReport"> {
  const docker = /docker|oom/i.test(input);
  const nginx = /nginx|gateway/i.test(input);
  const cascade = /cascad/i.test(input);
  const insufficient = /insufficient/i.test(input);
  const title = docker
    ? "Container exceeded its memory limit"
    : nginx
      ? "Upstream service unavailable"
      : cascade
        ? "Dependency outage propagated through services"
        : insufficient
          ? "Additional incident evidence required"
          : "Oracle listener unavailable";
  return {
    investigation_id: id,
    title,
    severity: insufficient ? "unknown" : "high",
    severity_rationale: "Synthetic demonstration incident",
    summary: `${title}. This is synthetic evidence for development [A1][K1].`,
    category: "demo",
    affected_technologies: [docker ? "Docker" : nginx ? "Nginx" : "Oracle"],
    affected_services: ["demo-api"],
    observed_facts: [
      {
        statement: "Connection attempts failed during the incident window.",
        evidence_ids: ["A1"],
      },
    ],
    inferences: [
      {
        statement: "An unavailable dependency is a likely contributor.",
        evidence_ids: ["A1", "K1"],
      },
    ],
    probable_causes: [
      {
        title,
        description: "Correlated logs suggest dependency unavailability.",
        reasoning: "The symptoms align with the supplied development fixture.",
        likelihood: "most_likely",
        evidence_ids: ["A1", "K1"],
        affected_components: ["demo-api"],
      },
    ],
    alternative_explanations: [],
    evidence: [
      {
        id: "A1",
        source_type: "attachment",
        title: "Synthetic incident log",
        excerpt: "DEMO: connection refused at 06:10 UTC",
        url: null,
        document_id: null,
        chunk_id: null,
        technology: null,
        category: null,
        retrieved_at: now(),
        relevance_score: null,
        official_source: false,
      },
      {
        id: "K1",
        source_type: "knowledge_base",
        title: "Synthetic recovery runbook",
        excerpt:
          "Verify service health before restarting any production service.",
        url: "https://example.com/runbook",
        document_id: null,
        chunk_id: null,
        technology: null,
        category: null,
        retrieved_at: now(),
        relevance_score: 0.9,
        official_source: false,
      },
    ],
    diagnostic_steps: [
      {
        title: "Inspect service status",
        description: "Review status and recent changes.",
        command: docker
          ? "docker inspect demo-api"
          : nginx
            ? "nginx -t"
            : "lsnrctl status",
        risk: "low",
        expected_outcome: "Confirm whether the service is available.",
        requires_human_approval: true,
      },
    ],
    remediation_steps: [
      {
        title: "Restore the dependency",
        description: "Follow the approved service recovery runbook.",
        risk: "medium",
        expected_outcome: "Connections recover.",
        requires_human_approval: true,
      },
    ],
    verification_steps: [
      {
        title: "Verify recovery",
        description: "Check application health and errors.",
        risk: "low",
        expected_outcome: "No new connection errors.",
        requires_human_approval: true,
      },
    ],
    rollback_steps: [
      {
        title: "Revert recent change",
        description: "Use the approved rollback procedure if recovery fails.",
        risk: "medium",
        expected_outcome: "Previous configuration restored.",
        requires_human_approval: true,
      },
    ],
    risks: ["Restarting production services may interrupt connections."],
    citations: [
      {
        id: "K1",
        title: "Synthetic recovery runbook",
        source_type: "knowledge_base",
        url: "https://example.com/runbook",
        document_id: null,
      },
    ],
    missing_information: insufficient ? ["Database host logs"] : [],
    remaining_uncertainty: ["Cause of the dependency outage"],
    limitations: ["This report is synthetic demo data."],
    evidence_sufficiency: {
      status: insufficient ? "insufficient" : "sufficient",
      rationale: insufficient
        ? "More logs are required."
        : "Fixture includes corroborating sources.",
      gaps: insufficient ? ["Host-level logs"] : [],
    },
    iteration_count: insufficient ? 2 : 1,
    duration_seconds: 2,
    generated_at: now(),
    markdown: `# ${title}\n\nSynthetic report. Review evidence before taking action.`,
    research_queries: ["dependency connection failures"],
  };
}

# Server-Sent Events

`GET /api/v1/investigations/{investigation_id}/events` → `text/event-stream`

## Connection
* Auth: `Authorization: Bearer <Better Auth JWT>` or `?access_token=<token>` (EventSource).
* Replay/reconnect: send `Last-Event-ID: <sequence>` (EventSource does this automatically) or
  `?after_sequence=<n>`. Without either, the stream replays from the first event.
* The first frame is `retry: 3000` (client reconnect delay, `SSE_RETRY_MS`).
* Heartbeat: an SSE comment `: heartbeat <utc iso>` every `SSE_HEARTBEAT_SECONDS` (15 s) while idle.
* The server closes the stream after a terminal event (`investigation.completed|failed|cancelled`). If the
  investigation is already terminal, the stream replays the remaining events and closes.
* Headers: `Cache-Control: no-cache`, `X-Accel-Buffering: no` (disable proxy buffering on Nginx).
* JSON alternative (polling/history): `GET /api/v1/investigations/{id}/event-history?after_sequence=&limit=`.

## Frame format
```
id: 7
event: retrieval.completed
data: {"id":"0b8f…","investigation_id":"5c1e…","sequence":7,"event_type":"retrieval.completed","timestamp":"2026-11-28T11:59:04.070364Z","agent":null,"message":"Knowledge base returned 6 candidate passages","metadata":{"source":"knowledge_base","iteration":1,"results":6,"vector_hits":10,"keyword_hits":8,"code_hits":3,"duplicates_removed":2,"duration_ms":412}}
```
`id:` is the per-investigation monotonic **sequence** (use it for replay); `data.id` is the persisted event UUID.

### `EventOut` schema
| Field | Type | Notes |
|---|---|---|
| `id` | uuid | persisted event id |
| `investigation_id` | uuid | |
| `sequence` | int | 1, 2, 3 … per investigation |
| `event_type` | enum | see below |
| `timestamp` | ISO-8601 UTC | |
| `agent` | string \| null | `incident_analyzer`, `research_planner`, `root_cause_investigator`, `remediation_agent`, `evaluation_agent`, `report_builder` |
| `message` | string | public, human-readable progress |
| `metadata` | object | public structured details (below) |

Only **public activity** is streamed: no prompts, model reasoning, raw attachment content, API keys or internal
exceptions. Messages and metadata are redacted before persistence.

## Event types
| Event | When | `metadata` |
|---|---|---|
| `investigation.started` | job begins | `attachments`, `max_research_retries` |
| `attachment.processing` | per attachment | `attachment_id`, `filename`, `size_bytes` |
| `attachment.processed` | digest built | `attachment_id`, `filename`, `total_lines`, `unique_templates`, `first_timestamp`, `last_timestamp`, `level_counts`, `error_codes`, `truncated`, `redactions` |
| `agent.started` | agent node starts | `iteration` |
| `agent.completed` | agent node ends | `iteration`, `duration_ms` + agent summary: analyzer `severity`,`category`,`error_codes`,`technologies`; planner `query_count`; investigator `probable_causes` (titles); remediation `remediation_steps`,`diagnostic_steps`; evaluation `sufficiency`,`needs_more_research` |
| `research.started` | after planning a round | `iteration`, `query_count` |
| `research.query.generated` | per query | `iteration`, `query` (sanitized), `source` (`knowledge_base`/`web`/`both`) |
| `research.retry` | evaluator requested more research | `iteration` (new round), `max_rounds`, `reason` |
| `retrieval.completed` | KB and web branches (2 per round) | `source`, `iteration`, `results`; KB: `vector_hits`,`keyword_hits`,`code_hits`,`duplicates_removed`,`duration_ms`; web: `extracted`,`official` or `skipped:true` |
| `reranking.completed` | evidence selected | `iteration`, `candidates`, `selected`, `below_threshold`, `reranker`, `duration_ms`, `evidence[]` (`id`,`title`,`source_type`,`url`,`relevance_score`) |
| `evaluation.completed` | evaluator done | `iteration`, `sufficiency`, `needs_more_research`, `research_exhausted`, `decision` (`report_builder`/`research_planner`) |
| `investigation.completed` | report persisted | `severity`, `title`, `iterations`, `evidence_sufficiency`, `duration_seconds` |
| `investigation.failed` | error | `error_code` (`provider_auth_failed`, `provider_rate_limited`, `provider_insufficient_credits`, `provider_timeout`, `invalid_model_output`, `model_unavailable`, `timeout`, `internal_error`, `interrupted`, `openrouter_key_missing`) |
| `investigation.cancelled` | user cancelled | – |

Typical order for one round: `investigation.started → attachment.* → agent.started(analyzer) → agent.completed →
agent.started(planner) → research.started → research.query.generated×N → agent.completed → retrieval.completed×2 →
reranking.completed → agent.* (investigator, remediation) → agent.started(evaluation) → evaluation.completed →
agent.completed → [research.retry …] → agent.*(report_builder) → investigation.completed`.

## TypeScript client example
```ts
import { fetchEventSource } from "@microsoft/fetch-event-source";

await fetchEventSource(`${API}/api/v1/investigations/${id}/events`, {
  headers: { Authorization: `Bearer ${token}` },
  onmessage(ev) {
    const event = JSON.parse(ev.data) as components["schemas"]["EventOut"];
    // ev.id === String(event.sequence)
    if (event.event_type === "investigation.completed") loadResult(id);
  },
  openWhenHidden: true,
});
```
Native EventSource: `new EventSource(url + "?access_token=" + token)`; listen with
`source.addEventListener("agent.completed", handler)` (named events) and close on terminal events.

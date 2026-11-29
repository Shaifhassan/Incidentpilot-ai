# API contract (v1)

* Base path: `/api/v1` (except `/health`, `/ready`). JSON over HTTPS. Timestamps are ISO-8601 UTC. IDs are UUIDs.
* Machine-readable spec: `GET /openapi.json`, Swagger UI `/docs`, ReDoc `/redoc`, and the committed
  standalone file [`docs/openapi.json`](openapi.json) (regenerate with `uv run python scripts/export_openapi.py`).
* Operation IDs equal the Python handler names (e.g. `post_message`, `get_investigation_result`) and are unique,
  so generated TypeScript clients have stable method names:
  `npx openapi-typescript docs/openapi.json -o src/api/schema.d.ts` (or `openapi-fetch`, `orval`, `hey-api`).
* Auth: `Authorization: Bearer <Better Auth JWT>` on every `/api/v1` route except `GET /api/v1/info`.
  See [AUTHENTICATION.md](AUTHENTICATION.md).
* Every response carries `X-Request-ID` (send your own `X-Request-ID` to correlate).

## Conventions

### Errors
```json
{ "error": { "code": "not_found", "message": "Conversation not found", "details": null, "request_id": "9f2c…" } }
```
| HTTP | `code` examples |
|---|---|
| 400 | `bad_request`, `invalid_openrouter_key`, `provider_auth_failed` |
| 401 | `unauthenticated`, `invalid_token`, `token_expired` |
| 403 | `read_only_document` |
| 404 | `not_found` (also for resources owned by other users) |
| 409 | `openrouter_key_missing`, `result_not_ready` (`details.status`), `investigation_finished`, `webhook_disabled`, `indexing_in_progress` |
| 413 | `payload_too_large` |
| 415 | `unsupported_media_type` |
| 422 | `validation_failed` (`details` = list of `{loc,msg,type}`), `model_not_found`, `model_incompatible`, `unreadable_file`, `unsafe_webhook_destination`, `attachment_conversation_mismatch` |
| 429 | `provider_rate_limited` |
| 502/504 | `provider_error`, `provider_timeout`, `request_timeout` |
| 503 | `service_unavailable`, `auth_not_configured` |
| 500 | `internal_error` (no internal details are ever returned) |

### Pagination
List endpoints accept `?limit=` (1–100, default 20) and `?offset=` (default 0) and return
`{ "items": [...], "total": 42, "limit": 20, "offset": 0 }`.

## Endpoints

| Method | Path | Success | Notes |
|---|---|---|---|
| GET | `/health` | 200 `HealthOut` | liveness, no auth |
| GET | `/ready` | 200/503 `ReadyOut` | database, storage, vector store checks |
| GET | `/api/v1/info` | 200 `InfoOut` | public capabilities (agents, models, upload limits, web research availability) |
| GET | `/api/v1/auth/me` | 200 `UserOut` | creates the user on first call and refreshes profile fields from the token claims (no separate sync endpoint) |
| GET / PATCH | `/api/v1/settings` | 200 `SettingsOut` | `SettingsPatch`: `default_model`, `temperature`, `max_output_tokens`, `timeout_seconds`, `preferences` |
| PUT | `/api/v1/settings/openrouter-key` | 200 `SettingsOut` | `{api_key, validate_key=true}`; key never returned |
| DELETE | `/api/v1/settings/openrouter-key` | 200 `SettingsOut` | |
| POST | `/api/v1/settings/openrouter-key/test` | 200 `KeyTestOut` | optional body `{api_key}` to test without storing |
| GET | `/api/v1/models` | 200 `ModelCatalogOut` | `?q=&structured_output=&free=&refresh=` |
| GET / PUT | `/api/v1/settings/agents` | 200 `AgentSettingsOut` | PUT `{agents: {<agent>: AgentModelOverride}, validate_models}` replaces overrides |
| GET / POST | `/api/v1/conversations` | 200 page / 201 `ConversationOut` | POST body optional `{title}` |
| GET / PATCH / DELETE | `/api/v1/conversations/{id}` | 200 `ConversationDetail` / 200 / 204 | DELETE cascades messages, investigations, events, attachments (+files) |
| GET | `/api/v1/conversations/{id}/messages` | 200 `MessagePage` | oldest first |
| POST | `/api/v1/conversations/{id}/messages` | **202** `MessageAccepted` | starts an investigation |
| POST | `/api/v1/attachments` | 201 `AttachmentOut` | multipart `file` (+ `conversation_id`) |
| GET / DELETE | `/api/v1/attachments/{id}` | 200 / 204 | |
| GET | `/api/v1/attachments/{id}/download` | 200 file | original bytes, `Content-Disposition: attachment` |
| GET | `/api/v1/investigations` | 200 `InvestigationPage` | `?conversation_id=&status=` |
| GET | `/api/v1/investigations/{id}` | 200 `InvestigationOut` | status polling |
| GET | `/api/v1/investigations/{id}/result` | 200 `IncidentReport` | 409 `result_not_ready` until completed |
| GET | `/api/v1/investigations/{id}/events` | 200 SSE | see [SSE_EVENTS.md](SSE_EVENTS.md) |
| GET | `/api/v1/investigations/{id}/event-history` | 200 `EventPage` | `?after_sequence=&limit≤500&offset=` |
| POST | `/api/v1/investigations/{id}/cancel` | 200 `CancelOut` | 409 if already terminal |
| GET | `/api/v1/knowledge-base/stats` | 200 `KnowledgeStatsOut` | |
| GET / POST | `/api/v1/knowledge-base/documents` | 200 page / **202** `KnowledgeDocumentOut` | list `?scope=all|system|private&status=&technology=&q=`; POST multipart |
| GET / DELETE | `/api/v1/knowledge-base/documents/{id}` | 200 `KnowledgeDocumentDetail` / 204 | `?chunk_limit=` (inspect chunks); DELETE removes vectors + file |
| POST | `/api/v1/knowledge-base/documents/{id}/reindex` | 202 | private documents only |
| POST | `/api/v1/knowledge-base/search` | 200 `KnowledgeSearchOut` | hybrid search |
| GET / POST | `/api/v1/webhooks` | 200 page / 201 `WebhookOut` | |
| PATCH / DELETE | `/api/v1/webhooks/{id}` | 200 / 204 | enable/disable via `{enabled}` |
| POST | `/api/v1/webhooks/{id}/test` | 200 `WebhookSendOut` | sends `webhook.test` |
| GET | `/api/v1/webhooks/{id}/deliveries` | 200 `WebhookDeliveryPage` | newest first; one row per attempt |
| POST | `/api/v1/investigations/{id}/webhooks/{webhook_id}/send` | 200 `WebhookSendOut` | explicit user action; requires completed report |

Agents (`AgentName`): `incident_analyzer`, `research_planner`, `root_cause_investigator`, `remediation_agent`,
`evaluation_agent`, `report_builder`. Investigation status: `queued | running | completed | failed | cancelled`.
Severity: `critical | high | medium | low | unknown`.

## Key flows with examples

### 1. Configure BYOK and models
```http
PUT /api/v1/settings/openrouter-key
{"api_key": "sk-or-v1-…", "validate_key": true}
```
```json
{"default_model":"openai/gpt-4o-mini","default_model_is_user_set":false,"temperature":0.1,"max_output_tokens":4096,
 "timeout_seconds":90.0,"preferences":{},"openrouter_key":{"configured":true,"hint":"…a1b2","validated_at":"2026-11-28T12:00:00Z"},
 "updated_at":"2026-11-28T12:00:00Z"}
```
```http
PUT /api/v1/settings/agents
{"agents": {"root_cause_investigator": {"model": "anthropic/claude-sonnet-4.5"},
            "evaluation_agent": {"model": "anthropic/claude-sonnet-4.5", "temperature": 0}}}
```
Response lists all six agents with `effective_model`, `inherits_default`, `recommended_tier` (`light`/`strong`)
and `warnings` per agent (e.g. no native structured outputs).

`GET /api/v1/models?structured_output=true` →
```json
{"items":[{"id":"openai/gpt-4o-mini","name":"OpenAI: GPT-4o-mini","context_length":128000,"max_completion_tokens":16384,
  "prompt_price_per_token":"0.00000015","completion_price_per_token":"0.0000006","supports_tools":true,
  "supports_structured_outputs":true,"supports_response_format":true,"input_modalities":["text","image"],
  "output_modalities":["text"],"is_free":false}],
 "total":1,"recommended":{"default":"openai/gpt-4o-mini","light":"openai/gpt-4o-mini","strong":"anthropic/claude-sonnet-4.5"},
 "source":"openrouter"}
```

### 2. Upload attachments (multipart)
```bash
curl -X POST "$API/api/v1/attachments" -H "Authorization: Bearer $TOKEN" \
  -F "file=@orders-api.log;type=text/plain" -F "conversation_id=$CONV"
```
```json
{"id":"7d0c…","conversation_id":"5b1f…","original_filename":"orders-api.log","safe_filename":"orders-api.log",
 "mime_type":"text/plain","size_bytes":18233,"sha256":"…","status":"processed","status_message":null,
 "line_count":82,"extracted_chars":18011,"redaction_count":40,"created_at":"2026-11-28T12:01:00Z"}
```
Allowed: `.log .txt .md .json .csv .pdf`, ≤ `MAX_UPLOAD_SIZE_MB` (20). Filenames are sanitized; text is
extracted and redacted at upload; the original file is kept for download by its owner.
`TS`: `const fd = new FormData(); fd.append("file", file); fd.append("conversation_id", id); fetch(url, {method:"POST", body: fd, headers:{Authorization}})`.

### 3. Start an investigation
```http
POST /api/v1/conversations/{conversation_id}/messages
{"content": "Checkout fails with ORA-12541 since 06:10 UTC", "attachment_ids": ["7d0c…"],
 "options": {"max_research_retries": 2, "web_research": true}}
```
`202 Accepted`
```json
{"message_id":"a1…","investigation_id":"5c1e…","conversation_id":"5b1f…","status":"queued",
 "events_url":"/api/v1/investigations/5c1e…/events","result_url":"/api/v1/investigations/5c1e…/result",
 "investigation_url":"/api/v1/investigations/5c1e…"}
```
Follow-up questions use the same endpoint in the same conversation; prior results are summarized as bounded
context and the report contains `follow_up_answer`.

### 4. Structured result (`GET /investigations/{id}/result`)
```json
{
  "investigation_id": "5c1e…", "title": "Oracle listener down after host reboot",
  "summary": "orders-api cannot connect because the Oracle listener on the DB host is not running [A1][K1]. …",
  "severity": "high", "severity_rationale": "Checkout unavailable in production", "category": "database_connectivity",
  "affected_technologies": ["Oracle Database 19c", "HikariCP"], "affected_services": ["orders-api"],
  "symptoms": ["HTTP 500 on checkout", "connection pool timeouts"], "error_codes": ["ORA-12541", "TNS-12541"],
  "observed_facts": [{"statement": "ORA-12541 repeated 40 times from 06:10", "evidence_ids": ["A1"]}],
  "inferences": [{"statement": "Listener did not start after patch reboot", "evidence_ids": ["A1", "K2"]}],
  "probable_causes": [{"title": "Listener not running", "description": "…", "reasoning": "…",
                       "likelihood": "most_likely", "evidence_ids": ["A1", "K1"], "affected_components": ["db-prod-02"]}],
  "alternative_explanations": [{"title": "Firewall blocking 1521", "description": "…", "why_less_likely": "…", "evidence_ids": []}],
  "evidence": [{"id": "A1", "source_type": "attachment", "title": "orders-api.log", "excerpt": "FILE: orders-api.log …",
                "url": null, "document_id": "7d0c…", "chunk_id": null, "technology": null, "category": null,
                "retrieved_at": "…", "relevance_score": null, "official_source": false},
               {"id": "K1", "source_type": "knowledge_base", "title": "Oracle Net listener and TNS connection errors …",
                "excerpt": "…", "url": "https://docs.oracle.com/…", "document_id": "…", "chunk_id": "…:0",
                "technology": "oracle", "category": "database_connectivity", "retrieved_at": "…",
                "relevance_score": 0.9999, "official_source": false}],
  "diagnostic_steps": [{"title": "Check listener status", "description": "…", "command": "lsnrctl status",
                        "risk": "low", "expected_outcome": "…", "requires_human_approval": true}],
  "remediation_steps": [ … ], "verification_steps": [ … ], "rollback_steps": [ … ],
  "risks": ["Brief connection errors while the listener restarts"],
  "citations": [{"id": "K1", "title": "…", "source_type": "knowledge_base", "url": "https://docs.oracle.com/…", "document_id": "…"}],
  "missing_information": ["listener.log from db-prod-02"], "remaining_uncertainty": ["why the listener did not auto-start"],
  "limitations": ["Web research was not available for this investigation."],
  "evidence_sufficiency": {"status": "sufficient", "rationale": "…", "gaps": []},
  "follow_up_answer": null, "iteration_count": 1, "research_queries": ["ORA-12541 TNS no listener", "…"],
  "duration_seconds": 41.7, "generated_at": "2026-11-28T12:03:00Z",
  "markdown": "# Oracle listener down after host reboot\n\n**Severity:** high · …"
}
```
* `likelihood` is qualitative; **no calibrated confidence/probability is produced**. `relevance_score` is a
  normalized reranker score for ordering only.
* Every step has `requires_human_approval: true`; commands are never executed by the service.
* `observed_facts` (directly visible) vs `inferences` (conclusions) are separated.

### 5. Knowledge base
Upload (multipart): `file` + optional `title`, `technology`, `category`, `source_url`, `product_version` →
`202 {status: "pending"}`; poll `GET /knowledge-base/documents/{id}` until `indexed` / `failed`.
Markdown front matter (`title`, `technology`, `category`, `source_url`, `product_version`) fills empty fields.
JSON "references" format: `[{"title","url","content","technology","category"}]` or `{"references":[…]}`.

```http
POST /api/v1/knowledge-base/search
{"query": "ORA-12541 TNS:no listener", "additional_queries": ["listener not running after reboot"],
 "top_k": 5, "technology": null, "include_system": true, "include_private": true, "rerank": true}
```
```json
{"hits":[{"chunk_id":"3f…:0","document_id":"3f…","title":"Oracle Net listener and TNS connection errors (…)",
  "text":"…","scope":"system","technology":"oracle","category":"database_connectivity",
  "source_url":"https://docs.oracle.com/…","product_version":"19c","error_codes":["ORA-12541","TNS-12541"],
  "fused_score":0.0489,"rerank_score":0.9999,"matched_by":["vector","keyword","error_code"]}],
 "stats":{"queries":2,"vector_hits":20,"keyword_hits":14,"code_hits":3,"fused_candidates":11,"duplicates_removed":1,
          "below_threshold":4,"returned":5,"reranker":"cross-encoder/ms-marco-MiniLM-L-6-v2","duration_ms":380}}
```

### 6. Webhooks
```http
POST /api/v1/webhooks
{"name": "n8n incident flow", "url": "https://n8n.example.com/webhook/incidentpilot", "enabled": true,
 "signing_secret": "optional-secret"}
```
→ `201 {"id","name","url","enabled","has_signing_secret":true,"created_at","updated_at"}` (secret is write-only).
Destinations must be public http(s) hosts (see business rules); otherwise 422 `unsafe_webhook_destination`.

Set `kind: "slack"` when creating a Slack destination. Its `url` must be an HTTPS Slack or GovSlack
incoming webhook URL under `/services/`. The backend encrypts the full URL and returns only its origin
in `WebhookOut.url`. Rotate the URL with PATCH or omit it to keep the current credential. The kind is
set at creation. Omitting `kind` creates a generic webhook. The optional signing secret applies to generic
webhooks.

Slack receives a JSON message with `text`. The test endpoint posts a test message. Approved report sends
include the investigation ID, title, severity, summary and probable root cause when available.

Send an approved report: `POST /api/v1/investigations/{id}/webhooks/{webhook_id}/send` →
```json
{"event_id":"e7…","status":"success","attempts":1,"http_status":200,
 "deliveries":[{"id":"…","webhook_id":"…","investigation_id":"…","event_id":"e7…","event_type":"investigation.report",
                "attempt":1,"status":"success","http_status":200,"error_message":null,"duration_ms":143,"attempted_at":"…"}]}
```

**Generic outgoing request** (`POST <webhook url>`, `Content-Type: application/json`):
| Header | Value |
|---|---|
| `X-IncidentPilot-Event` | `investigation.report` or `webhook.test` |
| `X-IncidentPilot-Event-Id` | UUID, identical across retries (deduplicate on it) |
| `X-IncidentPilot-Delivery-Attempt` | 1, 2, … |
| `X-IncidentPilot-Timestamp` | Unix seconds |
| `X-IncidentPilot-Signature` | `sha256=<hex HMAC-SHA256(secret, timestamp + "." + raw_body)>` (only when a secret is set) |

Payload:
```json
{"event_type":"investigation.report","event_id":"e7…","investigation_id":"5c1e…",
 "title":"Oracle listener down after host reboot","severity":"high","summary":"…",
 "probable_root_cause":{"title":"Listener not running","description":"…","likelihood":"most_likely"},
 "remediation":[{"title":"Start the listener","description":"…","command":"lsnrctl start","risk":"medium",
                 "expected_outcome":"…","requires_human_approval":true}],
 "verification":[…],"citations":[{"id":"K1","title":"…","source_type":"knowledge_base","url":"…","document_id":"…"}],
 "evidence_sufficiency":"sufficient","timestamp":"2026-11-28T12:05:00Z"}
```
No API keys, attachment content or evidence excerpts are sent. Verify signatures in n8n (Code node):
```js
const crypto = require('crypto');
const expected = 'sha256=' + crypto.createHmac('sha256', SECRET)
  .update(`${$json.headers['x-incidentpilot-timestamp']}.${rawBody}`).digest('hex');
```
Retries: up to `WEBHOOK_MAX_ATTEMPTS` (default 2) on network errors, timeouts, 408/425/429/5xx; 3xx redirects
are not followed and count as failure; each attempt is recorded in `/webhooks/{id}/deliveries`.

## Compatibility policy
The v1 contract is additive-only: new optional fields and endpoints may be added; existing fields are not
removed or renamed within v1. Clients should ignore unknown fields.

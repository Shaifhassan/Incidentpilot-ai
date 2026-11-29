# API contract

Authoritative input: `../backend/docs/openapi.json`; generated output: `src/api/schema.d.ts`. Regenerate with `pnpm generate:api`. No production endpoints or model catalog are invented.

Browser API origin defaults to `http://localhost:8080`; central transport appends `/api/v1`. Public `/info` supplies upload limits/capabilities. All other application requests use `Authorization: Bearer <Better Auth JWT>`. Tokens never enter query strings. Better Auth endpoints live separately under public `/api/auth` at frontend origin.

## Confirmed differences from original expectation

- `/auth/me` synchronizes and returns the user; there is no `POST /auth/sync`.
- List envelopes are `{items,total,limit,offset}`. History uses 30-row pages, messages 100-row pages; KB/webhook/delivery tables use 20-row pages.
- Message POST returns 202 `MessageAccepted`. Use investigation ID to load job/history/events/result.
- Incident upload multipart fields: `file`, optional `conversation_id`. An unbound new-chat attachment can be bound on message submission.
- Attachment statuses are `processed|failed`; client adds local ready/uploading/uploaded states.
- KB indexing statuses are `pending|indexing|indexed|failed`; poll every 5 seconds.
- KB metadata supports title, technology, category, product_version and source_url. No description field exists.
- Model override PUT replaces the complete `agents` map. Preserve unaffected overrides; null values inherit.
- Webhook secret field is `signing_secret`; response contains only `has_signing_secret`.
- Webhook creation accepts `kind: "generic" | "slack"` and defaults to generic. A Slack response exposes
  only the host origin in `url`. Editing can omit `url` to keep the current Slack credential.
- ActionStep has command/risk/expected_outcome/requires_human_approval; no separate precautions property. Render available schema fields.

## Domain operations

Auth/profile: `/auth/me`. Settings/key: `/settings`, `/settings/openrouter-key`, `/settings/openrouter-key/test`. Models/overrides: `/models`, `/settings/agents`.

Conversations: list/create, detail/rename/delete, paginated messages and accepted investigation submission. Attachments: upload, metadata and authenticated download. Investigations: list/status/result/history/events/cancel.

Knowledge: stats, filtered/paginated documents, upload/detail/reindex/delete, hybrid search. Webhooks: list/create/edit/delete/enable/test, delivery history and `/investigations/{id}/webhooks/{webhook_id}/send`.

## SSE and errors

Fetch stream uses Bearer header and `Last-Event-ID` sequence. Parse CRLF/LF, multiline data, named events, retry hints and heartbeat comments. Deduplicate sequences; reconnect with capped backoff; abort on navigation. Terminal completed/failed/cancelled closes stream. Fetch event history on mount, then resume active jobs. Poll job status as a fallback.

Error envelope: `{error:{code,message,details,request_id}}`. Display public message; one session refresh/retry after 401, then session-expired handling. Mutations are never automatically retried, avoiding duplicate submissions/deliveries.

Real FastAPI integration is exercised by `test:integration` with temporary storage and fake external providers; no production credentials are used.

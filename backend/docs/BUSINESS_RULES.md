# Business rules

Rules the implementation enforces. Each lists where it lives so changes stay consistent.

## Safety
1. **Never execute remediation.** The service only *suggests* commands. Every `ActionStep` has
   `requires_human_approval: true` (forced in `remediation_agent.postprocess`). No code path runs shell commands
   or calls infrastructure APIs.
2. **No fabricated confidence.** Causes use qualitative `likelihood` (`most_likely | plausible | less_likely`).
   `relevance_score` is a reranker ordering score, documented as not calibrated.
3. **Facts vs inferences.** Reports separate `observed_facts` (directly in evidence) from `inferences`.
4. **Citations must exist.** Agents may cite only known evidence ids (`A*`, `K*`, `W*`); unknown ids are dropped
   (`agents/common.valid_ids`). If nothing is cited, all evidence is listed as citations.
5. **Untrusted content.** Attachments, KB documents and web pages are wrapped in `<untrusted_*>`/`<evidence>`
   tags with tag-breaking sequences neutralized; system prompts instruct agents to ignore embedded instructions.

## Ownership & privacy
6. Every private resource is accessed through ownership-scoped repositories; others' resources → 404.
7. Private KB vectors are filtered by `owner_key` in LanceDB; system documents are shared and read-only.
8. Deleting a conversation deletes its messages, investigations, events, attachments and attachment files.
   Deleting a KB document deletes its vectors and stored file.
9. **Redaction** (`core/redaction.py`) runs on: attachment text at upload (stored extracted text is redacted),
   KB text before indexing, event messages/metadata, log lines, suggested commands. Originals remain
   downloadable only by their owner.
10. **External queries are sanitized** (`sanitize_search_query`): no credentials, emails, IPs, UUIDs, long hex
    tokens, internal hostnames, home paths or timestamps; max 300 chars. Raw logs are never sent to Tavily.
11. Webhook payloads never include API keys, attachment content or evidence excerpts.

## Model configuration (BYOK)
12. OpenRouter is the only generative provider and every user supplies their own key; there is no global key.
13. Keys are validated against OpenRouter before storage (unless `validate_key=false`), encrypted with Fernet,
    never returned (only a `…last4` hint), never logged (log redaction also masks `sk-or-` patterns).
14. All six agents inherit the user's default model (or `DEFAULT_MODEL`/`RECOMMENDED_LIGHT_MODEL`) unless
    overridden per agent. Recommended tiers: light (analyzer, planner, report builder), strong (investigator,
    remediation, evaluation).
15. Model ids are validated against the live catalog (422 `model_not_found`, `model_incompatible` for non-text
    models); missing structured-output support produces warnings and the prompt-and-parse fallback.
16. Starting an investigation without a usable key → 409 `openrouter_key_missing`.

## Investigations
17. One investigation per submitted message; follow-ups run in the same conversation with bounded context
    (last `CONVERSATION_HISTORY_MESSAGES` messages, previous reports summarized, max
    `CONVERSATION_CONTEXT_MAX_CHARS`). Raw prior logs are not resent.
18. Research rounds: `1 + max_research_retries` max (default retries 2, per-message override 0–5). Stop early when
    the evaluator says `sufficient`, says more research would not help, or the planner has no new query.
19. When retries are exhausted without sufficiency, the report is still produced with an explicit limitation
    and `missing_information` requests.
20. Lifecycle: `queued → running → completed | failed | cancelled`. Terminal states are final; cancel on a
    terminal investigation → 409. Cancelling a queued job cancels it before it starts.
21. Concurrency: at most `MAX_CONCURRENT_INVESTIGATIONS` running per process; investigations time out after
    `INVESTIGATION_TIMEOUT_SECONDS`.
22. Restart: queued/running investigations found at startup → `failed` with `error_code=interrupted`.
23. Severity scale: critical (outage/data loss/security), high (major degradation), medium (partial/workaround),
    low (minor/non-prod), unknown.

## Attachments
24. Allowed types `.log .txt .md .json .csv .pdf`; size ≤ `MAX_UPLOAD_SIZE_MB`; content must match type (PDF
    magic bytes; text must not be binary); filenames sanitized; scanned/encrypted PDFs rejected.
25. Logs are digested deterministically: repeated lines collapsed into templates with counts and line ranges,
    error/warn lines prioritized, original filenames, line numbers and timestamps preserved, bounded to
    `ATTACHMENT_DIGEST_MAX_CHARS` per file.
26. Up to 10 attachments per message; attachments must belong to the caller and to the same conversation.

## Knowledge base
27. Chunking 512 tokens / 50 overlap (embedding tokenizer); metadata stored per chunk: document/chunk ids,
    ownership, technology, category, source URL, product version, error codes.
28. Search results below `RAG_MIN_RELEVANCE_SCORE` (after cross-encoder rerank) are dropped.
29. Indexing is asynchronous: `pending → indexing → indexed | failed`. Reindex is rejected while indexing.

## Webhooks
30. Sending is always an explicit user action (`/test`, `/send`); nothing is sent automatically.
31. Destination must be http(s) (`WEBHOOK_ALLOW_HTTP`), without credentials, not localhost/`.local`/`.internal`/
    metadata hosts, and every resolved IP must be public (private, loopback, link-local incl. 169.254.169.254,
    CGNAT, multicast, reserved, IPv4-mapped private are blocked) unless `WEBHOOK_ALLOW_PRIVATE_DESTINATIONS=true`.
    Validation runs at create/update *and* at each send; the connection is pinned to the validated IP.
32. Redirects are never followed. Disabled webhooks cannot send reports (409 `webhook_disabled`).
33. Optional HMAC-SHA256 signature over `timestamp.body`; event id stable across retries for deduplication;
    bounded retries on transient failures; every attempt is recorded.

# Testing and evaluation

## Running tests
```bash
uv sync                                  # Windows: set UV_LINK_MODE=copy first
uv run pytest                            # SQLite, offline, ~25 s
TEST_DATABASE_URL=postgresql://user:pw@127.0.0.1:5432/db uv run pytest   # PostgreSQL (drops/creates tables!)
uv run ruff check app tests scripts migrations
```
Use a throwaway database for `TEST_DATABASE_URL`: fixtures run `drop_all/create_all` and the migration test
downgrades to base.

Tests are deterministic and offline: hash embeddings + lexical reranker (`EMBEDDING_BACKEND=hash`,
`RERANK_BACKEND=lexical`), mocked OpenRouter (`httpx.MockTransport`), `FakeTavily`, a scripted `StructuredLLM`
(`tests/fakes.py`), a mock webhook receiver and a fake DNS resolver. Auth uses real RS256 JWTs signed by a key
generated per test session.

| File | Covers |
|---|---|
| `test_health_auth.py` | health/ready/info, request id, security headers, OpenAPI contract (all spec endpoints, unique operation ids), CORS, token validation (expired, audience, issuer, anon role, wrong key, HS256 alg confusion), user sync, production config validation |
| `test_settings_models.py` | encrypted BYOK lifecycle (never returned), invalid keys, settings patch + model validation, per-agent overrides/inheritance/tiers/warnings, catalog filters, Model Manager resolution & strategy selection, provider error translation |
| `test_attachments_ownership.py` | upload/extract/redact/download/delete, size/type/content validation, PDF/JSON/CSV, cross-user isolation on every resource endpoint (404), conversation CRUD + cascade |
| `test_rag.py` | error codes, chunk size/overlap, parsing (front matter, JSON references), RRF, dedup, SQL filter safety, hybrid search (keyword, vector, exact code, ownership isolation, technology filter, threshold, LlamaIndex retriever, delete), KB route lifecycle, system docs read-only |
| `test_agents_graph.py` | JSON extraction/validation, schemas, injection fencing, each agent's post-processing, routing decisions, full graph: sufficient, bounded retries, retry-then-sufficient, zero retries + no web, cooperative cancellation, persist callback |
| `test_investigations_api.py` | key required, full flow (202 → events → result → SSE replay/Last-Event-ID/access_token → messages → follow-up context), live SSE with heartbeats, terminal-event race, cancel running/queued, provider failure, internal error not leaked, per-message retries, timeout, restart recovery, validation |
| `test_webhooks.py` | 15 SSRF destinations, IP pinning (IPv4/IPv6/port), CRUD/validation, signed test delivery, retries with stable event id, redirects not followed, history, report payload contents, disabled webhook |
| `test_core_utils.py` | redaction patterns, query sanitization, encryption, log digest, DB URL translation (Neon/Supabase/Railway/local), storage traversal, redaction of every sample incident file |
| `test_migrations.py` | Alembic upgrade/check/downgrade (PostgreSQL only) |

## Synthetic scenarios (`sample_incidents/`)
Regenerate with `uv run python scripts/generate_sample_incidents.py`. All names/IPs/credentials are fictional; some
logs intentionally contain fake secrets to exercise redaction.

| Scenario | Expected category | Expected probable cause |
|---|---|---|
| `oracle_connection` | database_connectivity | Oracle listener not running after the DB host reboot (ORA-12541/TNS-12541) |
| `docker_oom` | resource_exhaustion | container OOM-killed (exit 137): JVM `-Xmx768m` above the 512 MiB limit after v2.8.0 |
| `nginx_gateway` | network_gateway | catalog-service now listens on 8080 but Nginx upstream still targets 8081 (connection refused) |
| `linux_disk_exhaustion` | disk_capacity | root filesystem 100% full from a 37 GB debug log; PostgreSQL WAL writes fail |
| `cascading_failure` | cascading_failure | blocking `ALTER TABLE` lock on payments DB → Hikari pool exhaustion → gateway 503 + retry storm |
| `insufficient_evidence` | other | not determinable; report must be partial/insufficient and request missing information |

## Evaluation (`evaluations/dataset.json`, `scripts/run_evaluation.py`)
* **Retrieval** (always, offline-capable): hit@1/3/5, reciprocal rank and reranker score distributions per case.
* **End-to-end** (`--llm`, needs `OPENROUTER_API_KEY`): category accuracy, root-cause keyword-group coverage,
  remediation keyword coverage, acceptable evidence sufficiency, presence of missing-information requests,
  iterations, duration. Failures are recorded, not hidden.
Results are written to `evaluations/results/<timestamp>.json` (gitignored); summarize them in
IMPLEMENTATION_PROGRESS.md. Metrics are only ever reported from actual runs.

### Recorded results
| Date | Mode | Models | Result |
|---|---|---|---|
| 2026-11-28 | retrieval | bge-small-en-v1.5 + ms-marco-MiniLM-L-6-v2 | hit@1 1.0 · hit@3 1.0 · MRR 1.0 (5 cases); relevant score min 0.192; irrelevant median 0.0001 |
| 2026-11-28 | retrieval (offline) | hashing-384 + lexical | hit@1 1.0 · MRR 1.0 |
| – | end-to-end LLM | – | **not run yet** (no OpenRouter key in the build environment) |

## Smoke test against a deployment
`uv run python scripts/smoke_test.py --base-url <url> --jwt-secret <AUTH_JWT_SECRET> --issuer <AUTH_ISSUER> --audience <AUTH_AUDIENCE>
[--openrouter-key sk-or-… --model openai/gpt-4o-mini] [--scenario docker_oom]`

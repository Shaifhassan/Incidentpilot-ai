# Known issues, limitations and fallbacks

Honest list of what is not done, not verified, or behaves as a fallback. Update when items are resolved.

## Not verified in this environment

- Slack delivery to a live workspace requires an operator-provided incoming webhook URL.
| Item | Status | How to verify |
|---|---|---|
| Real LLM end-to-end investigation | **Not run** – no OpenRouter key was available. LLM paths are covered with a scripted fake; the real OpenRouter error path (invalid key → `provider_auth_failed`) and live catalog were verified | `OPENROUTER_API_KEY=… uv run python scripts/run_evaluation.py --llm` and `scripts/smoke_test.py --openrouter-key …` |
| Tavily web research | **Not run against Tavily** – no key; covered with a fake client | set `TAVILY_API_KEY` and run an investigation |
| Better Auth `jwt` plugin JWKS against a real Better Auth server | Verified with locally generated RS256 keys and HS256 shared-secret mode; claim names (`sub`, `email`, `name`, `image`), default issuer/audience and EdDSA signing follow the plugin docs but were **not** run against a real server | point `AUTH_JWKS_URL`/`AUTH_ISSUER`/`AUTH_AUDIENCE` at the frontend's Better Auth and call `/api/v1/auth/me` with a token from `authClient.token()` |
| Cloud deployment (Railway/Render) | Not deployed from here; Docker image + compose validated locally | follow `docs/DEPLOYMENT.md` |
| NeonDB / Supabase PostgreSQL | URL/TLS/pooler translation unit-tested; integration run on local PostgreSQL 17 only | set `DATABASE_URL` and run `migrate` + smoke test |

## Limitations (by design for the MVP)
1. **Single process.** Jobs and SSE wake-ups are in-process. Do not run multiple uvicorn workers/replicas: startup
   recovery would mark other replicas' running jobs as interrupted, and SSE wake-ups are local (streams still
   catch up on their own heartbeat poll). No distributed durability.
2. **Interrupted investigations are not resumed** (marked `failed/interrupted`).
3. **Blocking CPU work is not interruptible mid-call.** Cancellation/timeouts take effect at the next await after an
   embedding/rerank batch.
4. **Redaction is pattern-based.** It catches common credential formats, emails, card numbers, JWTs, connection
   strings, CLI password flags and `*_PASSWORD=`-style keys, but cannot guarantee removal of every secret.
5. **Prompt-injection resistance is best-effort** (fencing + instructions + deterministic post-processing).
6. **LanceDB FTS index is rebuilt after each document write** – fine for small/medium corpora; batch ingestion for
   large corpora would need incremental index optimization.
7. **No OCR** – scanned PDFs are rejected; encrypted PDFs are rejected.
8. **Event sequences** use `max+1` under an in-process lock (correct for one process). Status and terminal event are
   two writes; SSE streams wait up to 5 s for the terminal event after a terminal status.
9. **Unbound attachments** uploaded without ever being sent stay until deleted (no TTL cleanup job).
10. **No per-user API rate limiting**; provider rate limits are surfaced as `provider_rate_limited`.
11. **Webhook sending is synchronous** within the request (bounded by `WEBHOOK_TIMEOUT_SECONDS × WEBHOOK_MAX_ATTEMPTS`).
12. **Image size ≈ 2.1 GB** due to the torch CPU wheel; first model download ~220 MB.
13. **Retrieval evaluation is small** (5 scored cases over an 11-document curated corpus); the perfect hit@1 reflects
    an easy, in-domain corpus, not general performance.

## Environment notes (development)
* Windows + Docker Desktop: use `127.0.0.1` instead of `localhost` in `DATABASE_URL` when PostgreSQL is published only
  on IPv4; `localhost` resolves to `::1` first and each new connection pays a ~2 s retry.
* `uv sync` on Windows: set `UV_LINK_MODE=copy` (NLTK refuses hard-linked data files; see T11).
* Hugging Face on Windows warns about symlinks (cache still works).

## Fallbacks that exist
* Structured output: json_schema → function calling → prompt-and-parse (+1 repair).
* OpenRouter catalog unreachable → model ids accepted with a warning instead of blocking settings.
* No Tavily key / web disabled per message → KB-only research with an explicit limitation in the report.
* Planner returns no usable queries on round 1 → deterministic queries from error codes/technologies.
* Reranker `RERANK_BACKEND=lexical|none` and `EMBEDDING_BACKEND=hash` exist for tests/offline only (`hash` is rejected
  in production).

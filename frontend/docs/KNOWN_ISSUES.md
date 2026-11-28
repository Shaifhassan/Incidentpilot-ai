# Known issues and operational limits

- Live Google/GitHub OAuth and a real externally hosted Better Auth service have not been tested in this environment. The provided frontend-only Compose intentionally does not include an auth server. Configure AUTH_UPSTREAM and provider credentials before real sign-in.
- The deployment API at localhost:8080 was not running during verification. A separate temporary real FastAPI instance was used for integration, with isolated SQLite/storage, generated RS256 JWTs and fake external providers. This proves frontend/API interoperability, not deployed database, real OAuth, OpenRouter billing/LLM quality or Tavily connectivity.
- Tests cover Chromium desktop/mobile emulation. Safari/Firefox, a physical mobile device, and a full assistive-technology audit remain release checks.
- Draft text and selected real files are memory-only and survive route changes/recoverable errors, not a full browser reload. Completed/active investigations recover from backend after reload. This avoids persisting confidential incident text by default.
- History search covers loaded history pages; the backend does not support server-side conversation search. Load additional pages to expand coverage.
- If a message POST succeeds server-side but its response is lost, do not blindly resend; inspect restored conversation first. The backend does not expose an idempotency key. Automatic mutation retry is disabled.
- Removing an unsubmitted attachment from the composer deselects it; the uploaded backend object is not automatically deleted. Backend retention policies should clean abandoned uploads.
- P2 Markdown download, advanced workflow visualization and cost/token display are optional follow-ups. No backend cost data is invented.
- The backend itself has a first-user creation race under simultaneous private calls. This frontend serializes initial /auth/me to avoid it. Backend was not modified.

Next operational step: provide/run the external Better Auth service and the deployment API, then perform live Google/GitHub login, session restoration and a real paid-provider incident under an operator account. Keep those results distinct from deterministic tests.

Build emits a non-fatal chunk-size notice for the lazily loaded chat bundle (~505 kB before gzip), plus upstream Zod comment-annotation notices. Production browser checks pass; further bundle trimming is optional.

Provider provisioning instructions now live in AUTH_CREDENTIAL_SETUP.md. Following the credential steps still requires an external Better Auth server; the existing frontend-only Compose does not create one.

# Business rules

- Authentication is Better Auth cookie session + JWT plugin. Backend JWT verification and ownership are authoritative. No raw keys/tokens are persisted by the real frontend.
- Sync identity before private feature queries. Clear cache/drafts on account switch/logout; ignore stale async completions from prior account generations.
- Users may browse without BYOK. Sending requires a configured key and resolved default model; actual key validation is performed by backend.
- OpenRouter charges belong to the user. Key save validates and clears the password field. Stored key is never fetched; only configured/hint metadata is displayed.
- All models/prices/capabilities come from backend. Agent overrides inherit defaults unless set; PUT replaces the map, so edits preserve other overrides.
- Accept only configured extensions/size from public `/info` (20 MB and documented extensions as fallback). Do not submit during upload, empty input, unresolved upload failure, active job or pending submission. Enter respects IME; Shift+Enter inserts a newline.
- Attachment processing and KB indexing belong to backend. Incident files and persistent private knowledge are separate. Shared system documents cannot be edited/reindexed/deleted from UI.
- Event messages are public summaries. Show only actual supplied model/duration/iteration values. Never show private reasoning or fabricate confidence, sources or progress.
- Reports are backend-authoritative. Facts and inferences remain separate; insufficient evidence and remaining uncertainty remain visible. Commands are copy-only and require human approval.
- Cancel invokes the backend; closing/navigating UI does not claim cancellation.
- Webhook create/test/delivery are backend operations. Sending a report requires a selected enabled integration, displayed summary and explicit approval. Secrets are write-only and remain ephemeral.
- Markdown raw HTML is disabled; external links use safe targets/rel. Evidence links allow HTTP(S) only.
- Mock mode is development-only, visibly labeled, synthetic and never enabled by a production build. Test fixtures are not claims about real incidents.

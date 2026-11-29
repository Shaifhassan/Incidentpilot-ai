import { http, HttpResponse, delay } from "msw";
import {
  demoUser,
  demoSettings,
  demoModels,
  agentNames,
  makeReport,
} from "./fixtures";
import type { Schema } from "../api/services";
const stamp = () => new Date().toISOString();
const page = <T>(items: T[], url: URL) => {
  const limit = Number(url.searchParams.get("limit") || 20);
  const offset = Number(url.searchParams.get("offset") || 0);
  return {
    items: items.slice(offset, offset + limit),
    total: items.length,
    limit,
    offset,
  };
};
let loggedIn = true;
let settings = structuredClone(demoSettings);
let conversations: Schema<"ConversationOut">[] = [];
let messages: Schema<"MessageOut">[] = [];
let jobs: Schema<"InvestigationOut">[] = [];
let attachments: Schema<"AttachmentOut">[] = [];
let documents: Schema<"KnowledgeDocumentOut">[] = [];
let webhooks: Schema<"WebhookOut">[] = [];
let deliveries: Schema<"WebhookDeliveryOut">[] = [];
let overrides: Record<string, Schema<"AgentModelOverride">> = {};
const events: Record<string, Schema<"EventOut">[]> = {};
const reports: Record<string, Schema<"IncidentReport">> = {};
// Synthetic fixtures only: keep demo reloads meaningful, never persist real credentials.
export function persistMocks() {
  if (typeof sessionStorage === "undefined") return;
  sessionStorage.setItem(
    "incidentpilot-demo",
    JSON.stringify({
      loggedIn,
      settings,
      conversations,
      messages,
      jobs,
      attachments,
      documents,
      webhooks,
      deliveries,
      overrides,
      events,
      reports,
    }),
  );
}
export function restoreMocks() {
  if (typeof sessionStorage === "undefined") return;
  try {
    const raw = sessionStorage.getItem("incidentpilot-demo");
    if (!raw) return;
    const state = JSON.parse(raw);
    loggedIn = state.loggedIn;
    settings = state.settings;
    conversations = state.conversations;
    messages = state.messages;
    jobs = state.jobs;
    attachments = state.attachments;
    documents = state.documents;
    webhooks = state.webhooks;
    deliveries = state.deliveries;
    overrides = state.overrides;
    Object.assign(events, state.events);
    Object.assign(reports, state.reports);
  } catch {
    sessionStorage.removeItem("incidentpilot-demo");
  }
}
export function resetMocks() {
  if (typeof sessionStorage !== "undefined")
    sessionStorage.removeItem("incidentpilot-demo");
  loggedIn = true;
  settings = structuredClone(demoSettings);
  conversations = [];
  messages = [];
  jobs = [];
  attachments = [];
  documents = [];
  webhooks = [];
  deliveries = [];
  overrides = {};
  Object.keys(events).forEach((k) => delete events[k]);
  Object.keys(reports).forEach((k) => delete reports[k]);
}
const fail = (message: string, status = 404) =>
  HttpResponse.json({ error: { code: "mock_error", message } }, { status });
export const handlers = [
  http.get("*/api/auth/get-session", () =>
    HttpResponse.json(
      loggedIn
        ? {
            user: demoUser,
            session: {
              id: "demo-session",
              userId: demoUser.id,
              token: "demo-session",
              expiresAt: new Date(Date.now() + 86400000).toISOString(),
              createdAt: stamp(),
              updatedAt: stamp(),
            },
          }
        : null,
    ),
  ),
  http.get("*/api/auth/token", () =>
    loggedIn
      ? HttpResponse.json({ token: "synthetic-demo-jwt" })
      : fail("Session expired", 401),
  ),
  http.post("*/api/auth/sign-in/social", () => {
    loggedIn = true;
    return HttpResponse.json({
      redirect: true,
      url: location.origin + "/auth/callback",
    });
  }),
  http.post("*/api/auth/sign-out", () => {
    loggedIn = false;
    return HttpResponse.json({ success: true });
  }),
  http.all("*/api/v1/*", async ({ request }) => {
    const url = new URL(request.url);
    const path = url.pathname.replace("/api/v1/", "");
    const method = request.method;
    const parts = path.split("/");
    const id = parts[1];
    await delay(30);
    if (path === "info")
      return HttpResponse.json({
        name: "IncidentPilot demo",
        version: "demo",
        environment: "development",
        agents: agentNames,
        embedding_model: "demo",
        rerank_model: "demo",
        web_research_available: false,
        max_upload_size_mb: 20,
        allowed_attachment_extensions: [
          ".log",
          ".txt",
          ".md",
          ".json",
          ".csv",
          ".pdf",
        ],
        max_research_retries: 2,
        default_model: settings.default_model,
        models_loaded: {},
      });
    if (path === "auth/me")
      return HttpResponse.json({
        id: demoUser.id,
        external_id: demoUser.id,
        display_name: demoUser.name,
        email: demoUser.email,
        auth_provider: "demo",
        avatar_url: null,
        created_at: stamp(),
        last_login_at: stamp(),
      });
    if (path === "settings") {
      if (method === "PATCH")
        settings = { ...settings, ...((await request.json()) as object) };
      return HttpResponse.json(settings);
    }
    if (path === "settings/openrouter-key/test")
      return HttpResponse.json({
        valid: true,
        message: "Synthetic key validation succeeded.",
      });
    if (path === "settings/openrouter-key") {
      settings.openrouter_key = {
        configured: method === "PUT",
        hint: method === "PUT" ? "…demo" : null,
        validated_at: method === "PUT" ? stamp() : null,
      };
      return HttpResponse.json(settings);
    }
    if (path === "settings/tavily-key/test")
      return HttpResponse.json({
        valid: true,
        message: "Synthetic key validation succeeded.",
      });
    if (path === "settings/tavily-key") {
      settings.tavily_key = {
        configured: method === "PUT",
        hint: method === "PUT" ? "…demo" : null,
        validated_at: method === "PUT" ? stamp() : null,
      };
      return HttpResponse.json(settings);
    }
    if (path === "models") return HttpResponse.json(demoModels);
    if (path === "settings/agents") {
      if (method === "PUT")
        overrides = ((await request.json()) as { agents: typeof overrides })
          .agents;
      return HttpResponse.json({
        default_model: settings.default_model,
        agents: agentNames.map((agent) => ({
          agent,
          recommended_tier: "light",
          recommended_model: "demo/structured",
          override: overrides[agent] || {},
          effective_model: overrides[agent]?.model || settings.default_model,
          effective_temperature: 0.1,
          effective_max_output_tokens: 4096,
          effective_timeout_seconds: 90,
          inherits_default: !overrides[agent]?.model,
        })),
        warnings: {},
      });
    }
    if (parts[0] === "conversations") {
      if (!id) {
        if (method === "POST") {
          const body = (await request.json()) as { title?: string };
          const row = {
            id: crypto.randomUUID(),
            title: body.title || "New investigation",
            created_at: stamp(),
            updated_at: stamp(),
            message_count: 0,
            last_investigation_status: null,
          };
          conversations.unshift(row);
          return HttpResponse.json(row, { status: 201 });
        }
        return HttpResponse.json(page(conversations, url));
      }
      const c = conversations.find((c) => c.id === id);
      if (!c) return fail("Conversation not found");
      if (parts[2] === "messages") {
        if (method === "GET")
          return HttpResponse.json(
            page(
              messages.filter((m) => m.conversation_id === id),
              url,
            ),
          );
        const body = (await request.json()) as {
          content: string;
          attachment_ids: string[];
        };
        const jobId = crypto.randomUUID();
        const messageId = crypto.randomUUID();
        messages.push({
          id: messageId,
          conversation_id: id,
          role: "user",
          content: body.content,
          attachment_ids: body.attachment_ids,
          investigation_id: jobId,
          created_at: stamp(),
        });
        c.message_count = (c.message_count || 0) + 1;
        jobs.unshift({
          id: jobId,
          conversation_id: id,
          user_id: demoUser.id,
          input_message_id: messageId,
          status: "running",
          severity: null,
          title: null,
          error_code: null,
          error_message: null,
          iteration_count: 0,
          duration_seconds: null,
          cancel_requested: false,
          created_at: stamp(),
          started_at: stamp(),
          completed_at: null,
          has_result: false,
        });
        reports[jobId] = makeReport(jobId, body.content);
        events[jobId] = [
          {
            id: crypto.randomUUID(),
            investigation_id: jobId,
            sequence: 1,
            event_type: "investigation.started",
            timestamp: stamp(),
            agent: null,
            message: "Investigation started (synthetic demo)",
            metadata: {},
          },
          ...agentNames.flatMap((agent, i) => [
            {
              id: crypto.randomUUID(),
              investigation_id: jobId,
              sequence: i * 2 + 2,
              event_type: "agent.started" as const,
              timestamp: stamp(),
              agent,
              message: "Reviewing public incident evidence",
              metadata: { iteration: 1 },
            },
            {
              id: crypto.randomUUID(),
              investigation_id: jobId,
              sequence: i * 2 + 3,
              event_type: "agent.completed" as const,
              timestamp: stamp(),
              agent,
              message: "Evidence review complete",
              metadata: { iteration: 1, duration_ms: 100 },
            },
          ]),
        ];
        return HttpResponse.json(
          {
            message_id: messageId,
            investigation_id: jobId,
            conversation_id: id,
            status: "queued",
            events_url: `/api/v1/investigations/${jobId}/events`,
            result_url: `/api/v1/investigations/${jobId}/result`,
            investigation_url: `/api/v1/investigations/${jobId}`,
          },
          { status: 202 },
        );
      }
      if (method === "PATCH") Object.assign(c, await request.json());
      if (method === "DELETE") {
        conversations = conversations.filter((x) => x.id !== id);
        return new HttpResponse(null, { status: 204 });
      }
      return HttpResponse.json({
        ...c,
        recent_messages: messages.filter((m) => m.conversation_id === id),
      });
    }
    if (parts[0] === "attachments") {
      if (method === "POST") {
        const form = await request.formData();
        const file = form.get("file") as File;
        const row: Schema<"AttachmentOut"> = {
          id: crypto.randomUUID(),
          conversation_id: form.get("conversation_id") as string | null,
          original_filename: file.name,
          safe_filename: file.name,
          mime_type: file.type || "text/plain",
          size_bytes: file.size,
          sha256: "demo",
          status: "processed",
          status_message: null,
          line_count: 1,
          extracted_chars: file.size,
          redaction_count: 0,
          created_at: stamp(),
        };
        attachments.push(row);
        return HttpResponse.json(row, { status: 201 });
      }
      if (parts[2] === "download")
        return new HttpResponse("Synthetic attachment content", {
          headers: { "Content-Type": "text/plain" },
        });
      return HttpResponse.json(attachments.find((a) => a.id === id));
    }
    if (parts[0] === "investigations") {
      if (!id)
        return HttpResponse.json(
          page(
            jobs.filter(
              (j) =>
                !url.searchParams.get("conversation_id") ||
                j.conversation_id === url.searchParams.get("conversation_id"),
            ),
            url,
          ),
        );
      const job = jobs.find((j) => j.id === id);
      if (!job) return fail("Investigation not found");
      if (parts[2] === "result")
        return job.status === "completed"
          ? HttpResponse.json(reports[id])
          : fail("Result not ready", 409);
      if (parts[2] === "event-history")
        return HttpResponse.json(
          page(
            (events[id] || []).filter(
              (e) =>
                e.sequence >
                Number(url.searchParams.get("after_sequence") || 0),
            ),
            url,
          ),
        );
      if (parts[2] === "cancel") {
        job.status = "cancelled";
        job.cancel_requested = true;
        return HttpResponse.json({
          id,
          status: "cancelled",
          cancel_requested: true,
        });
      }
      if (parts[2] === "events") {
        const after = Number(request.headers.get("Last-Event-ID") || 0);
        const stream = new ReadableStream({
          async start(controller) {
            controller.enqueue(new TextEncoder().encode("retry: 1000\n\n"));
            for (const event of events[id].filter((e) => e.sequence > after)) {
              controller.enqueue(
                new TextEncoder().encode(
                  `id: ${event.sequence}\nevent: ${event.event_type}\ndata: ${JSON.stringify(event)}\n\n`,
                ),
              );
            }
            await delay(
              messages
                .find((m) => m.investigation_id === id)
                ?.content.includes("cancel this")
                ? 3000
                : 800,
            );
            if (job.status !== "cancelled") {
              job.status = "completed";
              job.has_result = true;
            }
            const terminal: Schema<"EventOut"> = {
              id: crypto.randomUUID(),
              investigation_id: id,
              sequence: (events[id].at(-1)?.sequence || 0) + 1,
              event_type:
                job.status === "cancelled"
                  ? "investigation.cancelled"
                  : "investigation.completed",
              timestamp: stamp(),
              message:
                job.status === "cancelled" ? "Cancelled" : "Report ready",
              metadata: {},
            };
            events[id].push(terminal);
            controller.enqueue(
              new TextEncoder().encode(
                `id: ${terminal.sequence}\nevent: ${terminal.event_type}\ndata: ${JSON.stringify(terminal)}\n\n`,
              ),
            );
            persistMocks();
            controller.close();
          },
        });
        return new HttpResponse(stream, {
          headers: { "Content-Type": "text/event-stream" },
        });
      }
      if (parts[2] === "webhooks") return deliver(parts[3], id);
      return HttpResponse.json(job);
    }
    if (path === "knowledge-base/stats")
      return HttpResponse.json({
        documents_total: documents.length,
        documents_by_status: {
          indexed: documents.filter((d) => d.status === "indexed").length,
          pending: documents.filter((d) => d.status === "pending").length,
        },
        documents_by_scope: { private: documents.length },
        documents_by_technology: {},
        chunks_total: documents.length * 3,
        chunks_accessible: documents.length * 3,
        embedding_model: "demo",
        rerank_model: "demo",
        chunk_size: 500,
        chunk_overlap: 100,
      });
    if (path === "knowledge-base/search") {
      const body = (await request.json()) as { query: string };
      return HttpResponse.json({
        hits: documents.map((d) => ({
          chunk_id: d.id + ":0",
          document_id: d.id,
          title: d.title,
          text: "Synthetic evidence excerpt matching: " + body.query,
          scope: d.scope,
          technology: d.technology,
          category: d.category,
          source_url: d.source_url,
          product_version: d.product_version,
          error_codes: [],
          fused_score: 0.1,
          rerank_score: 0.9,
          matched_by: ["keyword"],
        })),
        stats: { queries: 1, returned: documents.length, duration_ms: 10 },
      });
    }
    if (parts[0] === "knowledge-base" && parts[1] === "documents") {
      const docId = parts[2];
      if (!docId) {
        if (method === "POST") {
          const form = await request.formData();
          const file = form.get("file") as File;
          const d: Schema<"KnowledgeDocumentOut"> = {
            id: crypto.randomUUID(),
            scope: "private",
            owner_id: demoUser.id,
            title: String(form.get("title") || file.name),
            technology: form.get("technology") as string | null,
            category: form.get("category") as string | null,
            source_url: form.get("source_url") as string | null,
            product_version: form.get("product_version") as string | null,
            error_codes: [],
            original_filename: file.name,
            mime_type: file.type,
            size_bytes: file.size,
            status: "pending",
            status_message: null,
            chunk_count: 0,
            embedding_model: "demo",
            created_at: stamp(),
            updated_at: stamp(),
            indexed_at: null,
          };
          documents.push(d);
          setTimeout(() => {
            d.status = "indexed";
            d.chunk_count = 3;
          }, 500);
          return HttpResponse.json(d, { status: 202 });
        }
        const q = url.searchParams.get("q") || "";
        return HttpResponse.json(
          page(
            documents.filter(
              (d) =>
                d.title.includes(q) &&
                (!url.searchParams.get("status") ||
                  d.status === url.searchParams.get("status")) &&
                url.searchParams.get("scope") !== "system",
            ),
            url,
          ),
        );
      }
      const d = documents.find((d) => d.id === docId);
      if (!d) return fail("Document not found");
      if (method === "DELETE") {
        documents = documents.filter((d) => d.id !== docId);
        return new HttpResponse(null, { status: 204 });
      }
      if (parts[3] === "reindex") {
        d.status = "pending";
        setTimeout(() => {
          d.status = "indexed";
        }, 500);
      }
      return HttpResponse.json({ ...d, chunks: [] });
    }
    if (parts[0] === "webhooks") {
      if (!id) {
        if (method === "POST") {
          const b = (await request.json()) as Schema<"WebhookCreate">;
          const w = {
            id: crypto.randomUUID(),
            name: b.name,
            url: b.kind === "slack" ? new URL(b.url).origin : b.url,
            kind: b.kind ?? "generic",
            enabled: b.enabled ?? true,
            has_signing_secret: !!b.signing_secret,
            created_at: stamp(),
            updated_at: stamp(),
          };
          webhooks.push(w);
          return HttpResponse.json(w, { status: 201 });
        }
        return HttpResponse.json(page(webhooks, url));
      }
      const w = webhooks.find((w) => w.id === id);
      if (!w) return fail("Webhook not found");
      if (parts[2] === "test") return deliver(id);
      if (parts[2] === "deliveries")
        return HttpResponse.json(
          page(
            deliveries.filter((d) => d.webhook_id === id),
            url,
          ),
        );
      if (method === "PATCH") {
        const b = (await request.json()) as Schema<"WebhookPatch">;
        Object.assign(w, {
          name: b.name ?? w.name,
          url:
            b.url && w.kind === "slack"
              ? new URL(b.url).origin
              : (b.url ?? w.url),
          enabled: b.enabled ?? w.enabled,
          has_signing_secret:
            b.signing_secret === undefined
              ? w.has_signing_secret
              : !!b.signing_secret,
        });
      }
      if (method === "DELETE") {
        webhooks = webhooks.filter((w) => w.id !== id);
        return new HttpResponse(null, { status: 204 });
      }
      return HttpResponse.json(w);
    }
    return fail("Unimplemented mock endpoint: " + path);
  }),
];
function deliver(id: string, investigationId?: string) {
  const d: Schema<"WebhookDeliveryOut"> = {
    id: crypto.randomUUID(),
    webhook_id: id,
    investigation_id: investigationId || null,
    event_id: crypto.randomUUID(),
    event_type: investigationId ? "investigation.report" : "webhook.test",
    attempt: 1,
    status: "success",
    http_status: 200,
    error_message: null,
    duration_ms: 25,
    attempted_at: stamp(),
  };
  deliveries.unshift(d);
  return HttpResponse.json({
    event_id: d.event_id,
    status: "success",
    attempts: 1,
    http_status: 200,
    deliveries: [d],
  });
}

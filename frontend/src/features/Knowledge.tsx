import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { request } from "../api/client";
import { api, queryString, type Schema } from "../api/services";
import { client } from "../app/query";
import {
  Button,
  Modal,
  Field,
  Pager,
  ErrorBox,
  Loading,
  Empty,
  safeUrl,
} from "../components/ui";
import { validateFile } from "../lib/uploads";
export function Knowledge() {
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [scope, setScope] = useState("all");
  const [status, setStatus] = useState("");
  const [technology, setTechnology] = useState("");
  const [add, setAdd] = useState(false);
  const [view, setView] = useState<string>();
  const stats = useQuery({
    queryKey: ["kb-stats"],
    queryFn: () =>
      request<Schema<"KnowledgeStatsOut">>("/knowledge-base/stats"),
    refetchInterval: 5000,
  });
  const docs = useQuery({
    queryKey: ["documents", offset, search, scope, status, technology],
    queryFn: () =>
      request<Schema<"KnowledgeDocumentPage">>(
        "/knowledge-base/documents?" +
          queryString({ offset, q: search, scope, status, technology }),
      ),
    refetchInterval: 5000,
  });
  const action = useMutation({
    mutationFn: ({ id, remove }: { id: string; remove?: boolean }) =>
      request(
        `/knowledge-base/documents/${id}${remove ? "" : "/reindex"}`,
        remove ? "DELETE" : "POST",
      ),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["documents"] });
      client.invalidateQueries({ queryKey: ["kb-stats"] });
    },
  });
  return (
    <section className="page">
      <div className="row between">
        <div>
          <p className="eyebrow">YOUR TEAM’S CONTEXT</p>
          <h1>Knowledge base</h1>
          <p>Runbooks, references, and lessons from previous incidents.</p>
        </div>
        <Button variant="primary" onClick={() => setAdd(true)}>
          Add documents
        </Button>
      </div>
      {stats.data && (
        <div className="stats">
          {[
            [stats.data.documents_total, "Documents"],
            [stats.data.documents_by_status.indexed || 0, "Indexed"],
            [stats.data.chunks_accessible, "Accessible chunks"],
            [
              (stats.data.documents_by_status.failed || 0) +
                (stats.data.documents_by_status.pending || 0) +
                (stats.data.documents_by_status.indexing || 0),
              "Need attention",
            ],
          ].map(([n, label]) => (
            <div key={label}>
              <strong>{n}</strong>
              <span>{label}</span>
            </div>
          ))}
        </div>
      )}
      <div className="filters">
        <Field label="Search documents">
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
          />
        </Field>
        <Field label="Scope">
          <select
            value={scope}
            onChange={(e) => {
              setScope(e.target.value);
              setOffset(0);
            }}
          >
            <option value="all">All documents</option>
            <option value="private">Private</option>
            <option value="system">Shared system</option>
          </select>
        </Field>
        <Field label="Index status">
          <select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All statuses</option>
            {["pending", "indexing", "indexed", "failed"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
        <Field label="Technology">
          <input
            value={technology}
            onChange={(e) => {
              setTechnology(e.target.value);
              setOffset(0);
            }}
          />
        </Field>
      </div>
      <ErrorBox
        error={stats.error || docs.error || action.error}
        retry={() => docs.refetch()}
      />
      {docs.isPending && <Loading />}
      {docs.data?.items.length === 0 && (
        <Empty>
          No documents match. Upload a runbook or change your filters.
        </Empty>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Document</th>
              <th>Technology / category</th>
              <th>Status</th>
              <th>Chunks</th>
              <th>Added</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {docs.data?.items.map((d) => (
              <tr key={d.id}>
                <td>
                  <button className="text-button" onClick={() => setView(d.id)}>
                    {d.title}
                  </button>
                  <small>
                    {d.scope} · {d.original_filename}
                  </small>
                  {safeUrl(d.source_url) && (
                    <a
                      href={safeUrl(d.source_url)}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Source ↗
                    </a>
                  )}
                </td>
                <td>
                  {d.technology || "—"}
                  <small>{d.category}</small>
                </td>
                <td>
                  {d.status}
                  <small className="error">{d.status_message}</small>
                </td>
                <td>{d.chunk_count}</td>
                <td>{new Date(d.created_at).toLocaleDateString()}</td>
                <td>
                  {d.scope === "private" ? (
                    <div className="row">
                      <Button
                        disabled={
                          action.isPending ||
                          ["pending", "indexing"].includes(d.status)
                        }
                        onClick={() => action.mutate({ id: d.id })}
                      >
                        {d.status === "failed" ? "Retry" : "Reindex"}
                      </Button>
                      <Button
                        disabled={action.isPending}
                        onClick={() => {
                          if (confirm(`Delete ${d.title}?`))
                            action.mutate({ id: d.id, remove: true });
                        }}
                      >
                        Delete
                      </Button>
                    </div>
                  ) : (
                    <small>Read only</small>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Pager
        offset={offset}
        total={docs.data?.total || 0}
        onChange={setOffset}
      />
      <SearchPlayground />
      {add && <AddDocuments close={() => setAdd(false)} />}
      <Modal
        open={!!view}
        onOpenChange={() => setView(undefined)}
        title="Document details"
      >
        {view && <DocumentDetails id={view} />}
      </Modal>
    </section>
  );
}
function DocumentDetails({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["document", id],
    queryFn: () =>
      request<Schema<"KnowledgeDocumentDetail">>(
        `/knowledge-base/documents/${id}`,
      ),
  });
  return (
    <>
      {q.isPending && <Loading />}
      <ErrorBox error={q.error} />
      {q.data && (
        <>
          <h3>{q.data.title}</h3>
          <dl>
            {Object.entries(q.data)
              .filter(([k]) => k !== "chunks" && k !== "owner_id")
              .map(([k, v]) => (
                <div key={k}>
                  <dt>{k.replaceAll("_", " ")}</dt>
                  <dd>{Array.isArray(v) ? v.join(", ") : String(v ?? "—")}</dd>
                </div>
              ))}
          </dl>
          <h3>Indexed excerpts</h3>
          {q.data.chunks?.map((c, i) => (
            <pre key={i}>{JSON.stringify(c, null, 2)}</pre>
          ))}
        </>
      )}
    </>
  );
}
function AddDocuments({ close }: { close: () => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [values, setValues] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, string>>({});
  const info = useQuery({ queryKey: ["info"], queryFn: api.info });
  const save = useMutation({
    mutationFn: async () => {
      let failed = false;
      for (const file of files) {
        if (results[file.name] === "Queued for indexing") continue;
        try {
          const error = validateFile(
            file,
            info.data?.max_upload_size_mb,
            info.data?.allowed_attachment_extensions,
          );
          if (error) throw new Error(error);
          setResults((s) => ({ ...s, [file.name]: "Uploading…" }));
          const form = new FormData();
          form.append("file", file);
          Object.entries(values).forEach(([k, v]) => {
            if (v) form.append(k, v);
          });
          await request("/knowledge-base/documents", "POST", form);
          setResults((s) => ({ ...s, [file.name]: "Queued for indexing" }));
        } catch (e) {
          failed = true;
          setResults((s) => ({
            ...s,
            [file.name]: e instanceof Error ? e.message : "Upload failed",
          }));
        }
      }
      // Refresh the list in the background; don't make the dialog wait for it.
      void client.invalidateQueries({ queryKey: ["documents"] });
      void client.invalidateQueries({ queryKey: ["kb-stats"] });
      if (failed)
        throw new Error(
          "Some uploads failed. Correct the files or retry. Successful files will not be uploaded again.",
        );
    },
    // Close as soon as every file is uploaded; stay open on partial failure.
    onSuccess: () => close(),
  });
  return (
    <Modal
      open
      busy={save.isPending}
      onOpenChange={(o) => {
        if (!o && !save.isPending) close();
      }}
      title="Add knowledge documents"
      description="These documents become persistent private knowledge, separate from incident attachments."
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <Field label="Files">
          <input
            type="file"
            multiple
            required
            accept=".log,.txt,.md,.json,.csv,.pdf"
            onChange={(e) => {
              setFiles(Array.from(e.target.files || []));
              setResults({});
            }}
          />
        </Field>
        {[
          ["title", "Title (optional)"],
          ["technology", "Technology"],
          ["product_version", "Version"],
          ["source_url", "Source URL"],
        ].map(([k, label]) => (
          <Field key={k} label={label}>
            <input
              type={k === "source_url" ? "url" : "text"}
              value={values[k] || ""}
              onChange={(e) => setValues({ ...values, [k]: e.target.value })}
            />
          </Field>
        ))}
        <Field label="Category">
          <select
            value={values.category || ""}
            onChange={(e) => setValues({ ...values, category: e.target.value })}
          >
            <option value="">Choose category</option>
            {[
              "official_docs",
              "error_references",
              "troubleshooting",
              "recovery_runbooks",
              "historical_incidents",
              "system_architecture",
              "general_references",
            ].map((c) => (
              <option key={c} value={c}>
                {c.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </Field>
        <p className="muted">
          Optional descriptions are not supported by the backend contract.
        </p>
        {Object.entries(results).map(([name, status]) => (
          <p key={name} role="status">
            {name}: {status}
          </p>
        ))}
        <ErrorBox error={save.error} />
        <Button variant="primary" disabled={!files.length || save.isPending}>
          {save.isPending ? "Uploading…" : "Upload documents"}
        </Button>
      </form>
    </Modal>
  );
}
function SearchPlayground() {
  const [query, setQuery] = useState("");
  const search = useMutation({
    mutationFn: () =>
      request<Schema<"KnowledgeSearchOut">>("/knowledge-base/search", "POST", {
        query,
        top_k: 5,
        include_system: true,
        include_private: true,
        rerank: true,
      }),
  });
  // Several chunks of one document can match; group them so a single
  // document isn't shown as multiple "copies".
  const groups = [
    ...(search.data?.hits ?? [])
      .reduce((m, h) => {
        m.set(h.document_id, [...(m.get(h.document_id) ?? []), h]);
        return m;
      }, new Map<string, Schema<"SearchHit">[]>())
      .entries(),
  ];
  return (
    <section className="playground">
      <h2>Retrieval playground</h2>
      <p>See the evidence your incident response team can find.</p>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          search.mutate();
        }}
      >
        <input
          aria-label="Knowledge search query"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search for an error or recovery procedure"
          required
        />
        <Button disabled={!query.trim() || search.isPending}>
          Search knowledge
        </Button>
      </form>
      <ErrorBox error={search.error} />
      {search.isPending && <Loading />}
      {search.data?.hits.length === 0 && <Empty>No evidence found.</Empty>}
      {groups.map(([documentId, hits]) => (
        <article key={documentId}>
          <h3>{hits[0].title}</h3>
          <p>
            {hits[0].scope} · {hits[0].technology}
            {hits.length > 1 && ` · ${hits.length} matching excerpts`}
          </p>
          {hits.map((h, i) => (
            <div key={h.chunk_id}>
              <p>
                {hits.length > 1 && `Excerpt ${i + 1} · `}Relevance{" "}
                {h.rerank_score ?? h.fused_score}
              </p>
              <blockquote>{h.text}</blockquote>
            </div>
          ))}
          {safeUrl(hits[0].source_url) && (
            <a
              href={safeUrl(hits[0].source_url)}
              target="_blank"
              rel="noreferrer"
            >
              Open source ↗
            </a>
          )}
        </article>
      ))}
    </section>
  );
}

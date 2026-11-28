import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type Schema } from "../api/services";
import { request } from "../api/client";
import { streamEvents, terminal } from "../api/sse";
import { client } from "../app/query";
import {
  Button,
  CopyButton,
  Modal,
  ErrorBox,
  Loading,
  safeUrl,
} from "../components/ui";
import { RichText } from "../components/RichText";
import { SendReport } from "./Webhooks";
export function Investigation({
  id,
  onFollowUp,
}: {
  id: string;
  onFollowUp: () => void;
}) {
  const job = useQuery({
    queryKey: ["job", id],
    queryFn: () => request<Schema<"InvestigationOut">>(`/investigations/${id}`),
    refetchInterval: (q) =>
      ["queued", "running"].includes(q.state.data?.status || "")
        ? 10000
        : false,
  });
  const [events, setEvents] = useState<Schema<"EventOut">[]>([]);
  const [connection, setConnection] = useState("");
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    const controller = new AbortController();
    let last = 0;
    async function start() {
      try {
        let more = true;
        while (more && !controller.signal.aborted) {
          const page = await api.events(id, last);
          if (controller.signal.aborted) return;
          setEvents((old) =>
            [
              ...old,
              ...page.items.filter(
                (e) => !old.some((x) => x.sequence === e.sequence),
              ),
            ].sort((a, b) => a.sequence - b.sequence),
          );
          last = page.items.at(-1)?.sequence || last;
          more = page.items.length === 500;
        }
        if (
          controller.signal.aborted ||
          !["queued", "running"].includes(job.data?.status || "")
        )
          return;
        await streamEvents(
          id,
          last,
          (event) => {
            setEvents((old) =>
              old.some((e) => e.sequence === event.sequence)
                ? old
                : [...old, event],
            );
            if (terminal(event.event_type)) {
              setConnection("Finished");
              client.invalidateQueries({ queryKey: ["job", id] });
              client.invalidateQueries({ queryKey: ["messages"] });
              client.invalidateQueries({ queryKey: ["jobs"] });
              client.invalidateQueries({ queryKey: ["conversations"] });
            }
          },
          setConnection,
          controller.signal,
        );
      } catch (e) {
        if (!controller.signal.aborted) setError(e);
      }
    }
    if (job.data) void start();
    return () => controller.abort();
  }, [id, job.data?.status]);
  const result = useQuery({
    queryKey: ["report", id],
    queryFn: () => api.report(id),
    enabled: job.data?.status === "completed",
  });
  const cancel = useMutation({
    mutationFn: () => request(`/investigations/${id}/cancel`, "POST"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["job", id] }),
  });
  return (
    <article className="investigation">
      <details
        open={job.data?.status === "running" || job.data?.status === "queued"}
      >
        <summary>
          Investigation ·{" "}
          <span role="status">{job.data?.status || "Loading"}</span>{" "}
          {connection && <small> · {connection}</small>}
        </summary>
        <ol className="timeline">
          {events.map((e) => (
            <li key={e.sequence}>
              <strong>
                {e.agent?.replaceAll("_", " ") ||
                  e.event_type.replaceAll(".", " ")}
              </strong>
              <p>{e.message}</p>
              <small>
                {new Date(e.timestamp).toLocaleTimeString()}
                {e.metadata?.iteration !== undefined &&
                  ` · Round ${e.metadata.iteration}`}
                {e.metadata?.duration_ms !== undefined &&
                  ` · ${e.metadata.duration_ms} ms`}
                {e.metadata?.model !== undefined && ` · ${e.metadata.model}`}
              </small>
            </li>
          ))}
        </ol>
        {["queued", "running"].includes(job.data?.status || "") && (
          <Button
            disabled={cancel.isPending || job.data?.cancel_requested}
            onClick={() => cancel.mutate()}
          >
            {job.data?.cancel_requested
              ? "Cancellation requested"
              : "Stop investigation"}
          </Button>
        )}
      </details>
      {job.data?.error_message && <ErrorBox error={job.data.error_message} />}
      <ErrorBox error={job.error || result.error || cancel.error || error} />
      {job.data?.status === "completed" && result.isPending && <Loading />}
      {result.data && <Report report={result.data} onFollowUp={onFollowUp} />}
    </article>
  );
}
export function Report({
  report: r,
  onFollowUp,
}: {
  report: Schema<"IncidentReport">;
  onFollowUp: () => void;
}) {
  const [source, setSource] = useState<string>();
  const [sources, setSources] = useState(false);
  const evidence = r.evidence || [];
  const cite = (id: string) => {
    setSource(id);
    setSources(true);
  };
  return (
    <>
      <div className="report-heading">
        <span className={"badge severity-" + r.severity}>
          {r.severity} severity
        </span>
        <h2>{r.title}</h2>
        <p>{r.severity_rationale}</p>
      </div>
      <RichText text={r.summary} onCitation={cite} />
      {r.follow_up_answer && (
        <RichText text={r.follow_up_answer} onCitation={cite} />
      )}
      <p className="muted">
        {[
          ...(r.affected_services || []),
          ...(r.affected_technologies || []),
        ].join(" · ")}
      </p>
      <div className="notice">
        <strong>Evidence: {r.evidence_sufficiency.status}</strong>
        <p>{r.evidence_sufficiency.rationale}</p>
        {r.evidence_sufficiency.gaps?.map((g) => (
          <p key={g}>{g}</p>
        ))}
      </div>
      {(["observed_facts", "inferences"] as const).map((k) => (
        <section key={k}>
          <h3>
            {k === "observed_facts" ? "Observed facts" : "Inferred conclusions"}
          </h3>
          <ul>
            {r[k]?.map((f, i) => (
              <li key={i}>
                {f.statement}{" "}
                {f.evidence_ids?.map((id) => (
                  <button
                    className="citation"
                    key={id}
                    onClick={() => cite(id)}
                  >
                    [{id}]
                  </button>
                ))}
              </li>
            ))}
          </ul>
        </section>
      ))}
      <h3>Probable root causes</h3>
      {r.probable_causes?.map((c, i) => (
        <section key={i}>
          <h4>
            {c.title} · {c.likelihood.replaceAll("_", " ")}
          </h4>
          <RichText text={c.description} onCitation={cite} />
          <p>{c.reasoning}</p>
          {c.evidence_ids?.map((id) => (
            <button className="citation" key={id} onClick={() => cite(id)}>
              [{id}]
            </button>
          ))}
        </section>
      ))}
      {(
        [
          "diagnostic_steps",
          "remediation_steps",
          "verification_steps",
          "rollback_steps",
        ] as const
      ).map((k) => (
        <section key={k}>
          <h3>{k.replaceAll("_", " ")}</h3>
          {r[k]?.map((s, i) => (
            <div className="step" key={i}>
              <h4>
                {i + 1}. {s.title}
              </h4>
              <RichText text={s.description} />
              {s.command && (
                <div className="codeblock">
                  <pre>
                    <code>{s.command}</code>
                  </pre>
                  <CopyButton text={s.command} label="Copy command" />
                </div>
              )}
              <p>
                <strong>Risk: {s.risk}</strong> · Human approval required
              </p>
              <p>Expected outcome: {s.expected_outcome}</p>
            </div>
          ))}
        </section>
      ))}
      {!!r.alternative_explanations?.length && (
        <details>
          <summary>Alternative explanations</summary>
          {r.alternative_explanations.map((a, i) => (
            <div key={i}>
              <h4>{a.title}</h4>
              <p>{a.description}</p>
              <p>{a.why_less_likely}</p>
            </div>
          ))}
        </details>
      )}
      {(
        [
          "risks",
          "limitations",
          "missing_information",
          "remaining_uncertainty",
        ] as const
      ).map(
        (k) =>
          !!r[k]?.length && (
            <section key={k}>
              <h3>{k.replaceAll("_", " ")}</h3>
              <ul>
                {r[k]?.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </section>
          ),
      )}
      <div className="row wrap">
        <CopyButton text={r.markdown || r.summary} label="Copy report" />
        <Button
          onClick={() => {
            setSource(undefined);
            setSources(true);
          }}
        >
          Sources ({evidence.length})
        </Button>
        <SendReport report={r} />
        <Button onClick={onFollowUp}>Ask a follow-up</Button>
      </div>
      <p className="muted">
        {r.iteration_count} research rounds · {r.duration_seconds?.toFixed(1)}{" "}
        seconds
      </p>
      <Modal
        open={sources}
        onOpenChange={setSources}
        title="Sources and evidence"
        description="Evidence supplied by the investigation. Relevance scores are rankings, not probabilities."
      >
        {evidence.length === 0 && <p>No supporting evidence was returned.</p>}
        {evidence
          .filter((e) => !source || e.id === source)
          .map((e) => (
            <article key={e.id}>
              <h3>
                [{e.id}] {e.title}
              </h3>
              <p>
                {e.source_type} · {e.technology}{" "}
                {e.official_source && "· Official source"}
              </p>
              <blockquote>{e.excerpt}</blockquote>
              {safeUrl(e.url) && (
                <a href={safeUrl(e.url)} target="_blank" rel="noreferrer">
                  Open source ↗
                </a>
              )}
              <p>{e.document_id && `Document: ${e.document_id}`}</p>
              <small>
                {e.retrieved_at && `Retrieved ${e.retrieved_at}`}
                {e.relevance_score != null &&
                  ` · Relevance ${e.relevance_score}`}
              </small>
            </article>
          ))}
        {source && (
          <Button onClick={() => setSource(undefined)}>
            Show all evidence
          </Button>
        )}
      </Modal>
    </>
  );
}

import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { request } from "../api/client";
import type { Schema } from "../api/services";
import { client } from "../app/query";
import {
  Button,
  Modal,
  Field,
  ErrorBox,
  Loading,
  Empty,
  Pager,
  safeUrl,
} from "../components/ui";
const webhookSchema = z.object({
  name: z.string().min(1).max(255),
  url: z.url().refine((v) => /^https?:/.test(v), "Use an HTTP(S) URL"),
  signing_secret: z
    .string()
    .refine((v) => !v || v.length >= 8, "Use at least 8 characters"),
  enabled: z.boolean(),
});
type Form = z.infer<typeof webhookSchema>;
export function Webhooks() {
  const [offset, setOffset] = useState(0);
  const list = useQuery({
    queryKey: ["webhooks", offset],
    queryFn: () => request<Schema<"WebhookPage">>(`/webhooks?offset=${offset}`),
  });
  const [edit, setEdit] = useState<Schema<"WebhookOut"> | null | undefined>();
  const [history, setHistory] = useState<string>();
  const [notice, setNotice] = useState("");
  const mutate = useMutation({
    mutationFn: ({
      id,
      method,
      body,
      suffix = "",
    }: {
      id: string;
      method: string;
      body?: unknown;
      suffix?: string;
    }) =>
      request<Schema<"WebhookSendOut"> | undefined>(
        `/webhooks/${id}${suffix}`,
        method,
        body,
      ),
    onSuccess: (r) => {
      setNotice(r ? "Delivery: " + r.status : "Saved");
      client.invalidateQueries({ queryKey: ["webhooks"] });
    },
  });
  return (
    <>
      <div className="row between">
        <div>
          <h2>Integrations</h2>
          <p>Send approved reports to your existing workflows.</p>
        </div>
        <Button variant="primary" onClick={() => setEdit(null)}>
          Add webhook
        </Button>
      </div>
      {list.isPending && <Loading />}
      <ErrorBox error={list.error || mutate.error} />
      <p role="status">{notice}</p>
      {list.data?.items.length === 0 && (
        <Empty>
          No integrations yet. Add a webhook to deliver approved reports.
        </Empty>
      )}
      {list.data?.items.map((w) => (
        <article key={w.id}>
          <div className="row between">
            <div>
              <h3>{w.name}</h3>
              <a href={safeUrl(w.url)} target="_blank" rel="noreferrer">
                {w.url}
              </a>
              <p>
                {w.enabled ? "Enabled" : "Disabled"} ·{" "}
                {w.has_signing_secret
                  ? "Signed deliveries"
                  : "No signing secret"}
              </p>
            </div>
            <div className="row wrap">
              <Button onClick={() => setEdit(w)}>Edit</Button>
              <Button
                disabled={mutate.isPending}
                onClick={() =>
                  mutate.mutate({
                    id: w.id,
                    method: "PATCH",
                    body: { enabled: !w.enabled },
                  })
                }
              >
                {w.enabled ? "Disable" : "Enable"}
              </Button>
              <Button
                disabled={!w.enabled || mutate.isPending}
                onClick={() =>
                  mutate.mutate({ id: w.id, method: "POST", suffix: "/test" })
                }
              >
                Test
              </Button>
              <Button onClick={() => setHistory(w.id)}>Delivery history</Button>
              <Button
                variant="danger"
                onClick={() => {
                  if (confirm(`Delete ${w.name}?`))
                    mutate.mutate({ id: w.id, method: "DELETE" });
                }}
              >
                Delete
              </Button>
            </div>
          </div>
        </article>
      ))}
      <Pager
        offset={offset}
        total={list.data?.total || 0}
        onChange={setOffset}
      />
      {edit !== undefined && (
        <WebhookEditor value={edit} close={() => setEdit(undefined)} />
      )}
      <Modal
        open={!!history}
        onOpenChange={() => setHistory(undefined)}
        title="Delivery history"
      >
        {history && <DeliveryHistory id={history} />}
      </Modal>
    </>
  );
}
function WebhookEditor({
  value,
  close,
}: {
  value: Schema<"WebhookOut"> | null;
  close: () => void;
}) {
  const form = useForm<Form>({
    resolver: zodResolver(webhookSchema),
    defaultValues: {
      name: value?.name || "",
      url: value?.url || "",
      signing_secret: "",
      enabled: value?.enabled ?? true,
    },
  });
  const [removeSecret, setRemoveSecret] = useState(false);
  const save = useMutation({
    mutationFn: (v: Form) =>
      request(
        value ? `/webhooks/${value.id}` : "/webhooks",
        value ? "PATCH" : "POST",
        {
          ...v,
          signing_secret: v.signing_secret || (removeSecret ? "" : undefined),
        },
      ),
    onSuccess: () => {
      form.reset();
      client.invalidateQueries({ queryKey: ["webhooks"] });
      close();
    },
  });
  return (
    <Modal
      open
      onOpenChange={close}
      title={value ? "Edit webhook" : "New webhook"}
      description="Secrets are stored by the backend and never returned."
    >
      <form onSubmit={form.handleSubmit((v) => save.mutate(v))}>
        <Field label="Name">
          <input {...form.register("name")} />
        </Field>
        <Field label="Destination URL">
          <input {...form.register("url")} placeholder="https://…" />
        </Field>
        <Field label="Signing secret (optional)">
          <input
            type="password"
            autoComplete="new-password"
            {...form.register("signing_secret")}
          />
        </Field>
        {value?.has_signing_secret && (
          <label>
            <input
              type="checkbox"
              checked={removeSecret}
              onChange={(e) => setRemoveSecret(e.target.checked)}
            />{" "}
            Remove existing secret
          </label>
        )}
        <label>
          <input type="checkbox" {...form.register("enabled")} /> Enabled
        </label>
        {Object.values(form.formState.errors).map((e, i) => (
          <p className="error" key={i}>
            {e.message}
          </p>
        ))}
        <ErrorBox error={save.error} />
        <Button variant="primary" disabled={save.isPending}>
          Save webhook
        </Button>
      </form>
    </Modal>
  );
}
function DeliveryHistory({ id }: { id: string }) {
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: ["deliveries", id, offset],
    queryFn: () =>
      request<Schema<"WebhookDeliveryPage">>(
        `/webhooks/${id}/deliveries?offset=${offset}`,
      ),
  });
  return (
    <>
      {q.isPending && <Loading />}
      <ErrorBox error={q.error} />
      {q.data?.items.length === 0 && <Empty>No delivery attempts yet.</Empty>}
      {q.data?.items.map((d) => (
        <article key={d.id}>
          <strong>
            {d.status} · HTTP {d.http_status ?? "—"}
          </strong>
          <p>
            Attempt {d.attempt} · {new Date(d.attempted_at).toLocaleString()}
          </p>
          <p>{d.error_message}</p>
        </article>
      ))}
      <Pager offset={offset} total={q.data?.total || 0} onChange={setOffset} />
    </>
  );
}
export function SendReport({ report }: { report: Schema<"IncidentReport"> }) {
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState("");
  const [approved, setApproved] = useState(false);
  const q = useQuery({
    queryKey: ["webhooks", "send"],
    queryFn: () => request<Schema<"WebhookPage">>("/webhooks?limit=100"),
    enabled: open,
  });
  const send = useMutation({
    mutationFn: () =>
      request<Schema<"WebhookSendOut">>(
        `/investigations/${report.investigation_id}/webhooks/${selected}/send`,
        "POST",
      ),
  });
  return (
    <>
      <Button
        onClick={() => {
          setOpen(true);
          setApproved(false);
          send.reset();
        }}
      >
        Send webhook
      </Button>
      <Modal
        title="Approve report delivery"
        open={open}
        onOpenChange={setOpen}
        description="The backend sends the report summary, causes, remediation and citations to the selected integration."
      >
        <h3>{report.title}</h3>
        <p>{report.summary}</p>
        <Field label="Integration">
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            <option value="">Select enabled webhook</option>
            {q.data?.items
              .filter((w) => w.enabled)
              .map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name} — {w.url}
                </option>
              ))}
          </select>
        </Field>
        <label>
          <input
            type="checkbox"
            checked={approved}
            onChange={(e) => setApproved(e.target.checked)}
          />{" "}
          I approve sending this report to this destination.
        </label>
        <ErrorBox error={q.error || send.error} />
        {send.data && (
          <p role="status">
            Delivery {send.data.status} · {send.data.attempts} attempts · HTTP{" "}
            {send.data.http_status ?? "—"}
          </p>
        )}
        <Button
          variant="primary"
          disabled={!selected || !approved || send.isPending || send.isSuccess}
          onClick={() => send.mutate()}
        >
          Confirm and send report
        </Button>
      </Modal>
    </>
  );
}

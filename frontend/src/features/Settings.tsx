import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type Schema } from "../api/services";
import { auth, request } from "../api/client";
import { client } from "../app/query";
import { useUI } from "../stores/ui";
import { Button, Field, ErrorBox, Loading } from "../components/ui";
import { Webhooks } from "./Webhooks";
type KeyStatus = { configured: boolean; hint?: string | null };
const mask = (k?: KeyStatus) =>
  `${"•".repeat(12)}${(k?.hint || "").replace("…", "")}`;
function KeyPanel({
  title,
  intro,
  link,
  linkLabel,
  field,
  path,
  name,
  status,
  loadError,
}: {
  title: string;
  intro: string;
  link: string;
  linkLabel: string;
  field: string;
  path: string;
  name: string;
  status?: KeyStatus;
  loadError: unknown;
}) {
  const [key, setKey] = useState("");
  const [show, setShow] = useState(false);
  const [notice, setNotice] = useState("");
  const change = useMutation({
    mutationFn: async (action: "save" | "remove" | "test") => {
      if (action === "test") {
        const r = await request<Schema<"KeyTestOut">>(
          `${path}/test`,
          "POST",
          key ? { api_key: key } : undefined,
        );
        setNotice(`${r.valid ? "Valid" : "Invalid"}: ${r.message}`);
        return;
      }
      await request(
        path,
        action === "save" ? "PUT" : "DELETE",
        action === "save" ? { api_key: key, validate_key: true } : undefined,
      );
      setKey("");
      setNotice(
        action === "save" ? "Key validated and saved." : "Key removed.",
      );
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["settings"] }),
  });
  return (
    <section aria-label={title}>
      <h2>{title}</h2>
      <p>{intro}</p>
      <p>
        {status?.configured
          ? `Connected · ${mask(status)}`
          : "No key configured"}
      </p>
      <a href={link} target="_blank" rel="noreferrer">
        {linkLabel} ↗
      </a>
      <Field label={field}>
        <input
          autoComplete="off"
          type={show ? "text" : "password"}
          value={key}
          onChange={(e) => setKey(e.target.value)}
          placeholder={
            status?.configured
              ? `${mask(status)} (saved — paste a new key to replace)`
              : "Paste your key"
          }
        />
      </Field>
      <div className="row wrap">
        <Button onClick={() => setShow(!show)}>
          {show ? "Hide" : "Show"} key
        </Button>
        <Button
          disabled={change.isPending || (!key && !status?.configured)}
          onClick={() => change.mutate("test")}
        >
          Test connection
        </Button>
        <Button
          variant="primary"
          disabled={!key || change.isPending}
          onClick={() => change.mutate("save")}
        >
          Validate and save
        </Button>
        <Button
          disabled={!status?.configured || change.isPending}
          onClick={() => {
            if (confirm(`Remove your ${name} key?`)) change.mutate("remove");
          }}
        >
          Remove key
        </Button>
      </div>
      <p role="status">{notice}</p>
      <ErrorBox error={loadError || change.error} />
    </section>
  );
}
export function KeySettings() {
  const q = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  return (
    <KeyPanel
      title="OpenRouter connection"
      intro="Charges go directly to your OpenRouter account. Keys are encrypted by the backend and never saved in this browser."
      link="https://openrouter.ai/keys"
      linkLabel="Get an OpenRouter key"
      field="OpenRouter API key"
      path="/settings/openrouter-key"
      name="OpenRouter"
      status={q.data?.openrouter_key}
      loadError={q.error}
    />
  );
}
export function TavilyKeySettings() {
  const q = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  return (
    <KeyPanel
      title="Web research (Tavily)"
      intro="Optional. Add your own Tavily key to let investigations search the web for official documentation. Without it, investigations use only your knowledge base and attachments. Usage is billed to your Tavily account."
      link="https://app.tavily.com/home"
      linkLabel="Get a Tavily key"
      field="Tavily API key"
      path="/settings/tavily-key"
      name="Tavily"
      status={q.data?.tavily_key}
      loadError={q.error}
    />
  );
}
export function ModelSettings({
  onboarding = false,
}: {
  onboarding?: boolean;
}) {
  const q = useQuery({ queryKey: ["models"], queryFn: api.models });
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: api.agents,
    enabled: !onboarding,
  });
  const [search, setSearch] = useState("");
  const save = useMutation({
    mutationFn: (body: Schema<"SettingsPatch">) => api.saveSettings(body),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["settings"] });
      client.invalidateQueries({ queryKey: ["agents"] });
    },
  });
  const override = useMutation({
    mutationFn: ({
      agent,
      patch,
    }: {
      agent?: string;
      patch?: Schema<"AgentModelOverride">;
    }) => {
      const values = Object.fromEntries(
        (agents.data?.agents || []).map((a) => [
          a.agent,
          a.agent === agent ? { ...a.override, ...patch } : a.override,
        ]),
      );
      return request("/settings/agents", "PUT", {
        agents: agent ? values : {},
        validate_models: true,
      });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["agents"] }),
  });
  const models =
    q.data?.items.filter((m) =>
      (m.id + " " + m.name).toLowerCase().includes(search.toLowerCase()),
    ) || [];
  const options = (current?: string) => (
    <>
      {current && !models.some((m) => m.id === current) && (
        <option value={current}>{current}</option>
      )}
      {models.map((m) => (
        <option key={m.id} value={m.id}>
          {m.name}
        </option>
      ))}
    </>
  );
  return (
    <>
      <h2>AI models</h2>
      <p>One default model, with optional overrides for each specialist.</p>
      <Field label="Search model catalog">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search by name or model ID"
        />
      </Field>
      {q.isPending && <Loading />}
      <Field label="Default model">
        <select
          value={settings.data?.default_model || ""}
          disabled={save.isPending}
          onChange={(e) => save.mutate({ default_model: e.target.value })}
        >
          <option value="">Choose model</option>
          {options(settings.data?.default_model)}
        </select>
      </Field>
      {q.data?.items
        .filter((m) => m.id === settings.data?.default_model)
        .map((m) => (
          <div className="muted" key={m.id}>
            <p>
              {m.context_length?.toLocaleString()} context · Tools:{" "}
              {m.supports_tools ? "yes" : "no"} · Structured output:{" "}
              {m.supports_structured_outputs ? "yes" : "no"}
            </p>
            <p>
              Input ${m.prompt_price_per_token}/token · Output $
              {m.completion_price_per_token}/token
            </p>
            {!m.supports_structured_outputs && (
              <p className="warning">
                This model may need JSON repair because native structured output
                is unavailable.
              </p>
            )}
          </div>
        ))}
      {!onboarding && (
        <>
          <div className="row">
            <Field label="Temperature">
              <input
                type="number"
                min="0"
                max="2"
                step="0.1"
                key={settings.data?.temperature}
                defaultValue={settings.data?.temperature}
                onBlur={(e) => {
                  if (e.target.checkValidity())
                    save.mutate({ temperature: Number(e.target.value) });
                }}
              />
            </Field>
            <Field label="Max output tokens">
              <input
                type="number"
                min="256"
                max="32000"
                key={settings.data?.max_output_tokens}
                defaultValue={settings.data?.max_output_tokens}
                onBlur={(e) => {
                  if (e.target.checkValidity())
                    save.mutate({ max_output_tokens: Number(e.target.value) });
                }}
              />
            </Field>
          </div>
          <h3>Agent overrides</h3>
          <Button
            disabled={override.isPending}
            onClick={() => override.mutate({})}
          >
            Reset all overrides
          </Button>
          {agents.data?.agents.map((a) => (
            <article key={a.agent}>
              <h4>{a.agent.replaceAll("_", " ")}</h4>
              <Field label="Model override">
                <select
                  disabled={override.isPending}
                  value={a.override.model || ""}
                  onChange={(e) =>
                    override.mutate({
                      agent: a.agent,
                      patch: { model: e.target.value || null },
                    })
                  }
                >
                  <option value="">Inherit default</option>
                  {options(a.override.model || undefined)}
                </select>
              </Field>
              <div className="row wrap">
                <Field label="Agent temperature (blank inherits)">
                  <input
                    type="number"
                    min="0"
                    max="2"
                    step="0.1"
                    key={`${a.agent}-temperature-${a.override.temperature}`}
                    defaultValue={a.override.temperature ?? ""}
                    disabled={override.isPending}
                    onBlur={(e) => {
                      if (e.target.checkValidity())
                        override.mutate({
                          agent: a.agent,
                          patch: {
                            temperature:
                              e.target.value === ""
                                ? null
                                : Number(e.target.value),
                          },
                        });
                    }}
                  />
                </Field>
                <Field label="Agent output tokens (blank inherits)">
                  <input
                    type="number"
                    min="256"
                    max="32000"
                    key={`${a.agent}-tokens-${a.override.max_output_tokens}`}
                    defaultValue={a.override.max_output_tokens ?? ""}
                    disabled={override.isPending}
                    onBlur={(e) => {
                      if (e.target.checkValidity())
                        override.mutate({
                          agent: a.agent,
                          patch: {
                            max_output_tokens:
                              e.target.value === ""
                                ? null
                                : Number(e.target.value),
                          },
                        });
                    }}
                  />
                </Field>
                <Button
                  disabled={override.isPending}
                  onClick={() =>
                    override.mutate({
                      agent: a.agent,
                      patch: {
                        model: null,
                        temperature: null,
                        max_output_tokens: null,
                        timeout_seconds: null,
                      },
                    })
                  }
                >
                  Reset agent
                </Button>
              </div>
              <small>
                Resolved: {a.effective_model} ·{" "}
                {a.inherits_default ? "inherited" : "custom"}
              </small>
              {agents.data?.warnings?.[a.agent]?.map((w) => (
                <p key={w} className="warning">
                  {w}
                </p>
              ))}
            </article>
          ))}
        </>
      )}
      <ErrorBox
        error={
          q.error ||
          settings.error ||
          agents.error ||
          save.error ||
          override.error
        }
      />
      {save.isSuccess && <p role="status">Model settings saved.</p>}
    </>
  );
}
export function Settings() {
  const { tab = "general" } = useParams();
  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const ui = useUI();
  const [error, setError] = useState<unknown>();
  return (
    <section className="page">
      <p className="eyebrow">MAKE IT YOURS</p>
      <h1>Settings</h1>
      <nav className="tabs">
        {[
          ["general", "General"],
          ["api", "OpenRouter API"],
          ["models", "AI models"],
          ["integrations", "Integrations"],
          ["appearance", "Appearance"],
        ].map(([id, label]) => (
          <Link
            className={tab === id ? "active" : ""}
            key={id}
            to={"/app/settings/" + id}
          >
            {label}
          </Link>
        ))}
      </nav>
      {tab === "general" && (
        <>
          <h2>Your account</h2>
          {me.isPending && <Loading />}
          <h3>{me.data?.display_name}</h3>
          <p>{me.data?.email}</p>
          <p>Identity provider: {me.data?.auth_provider || "Better Auth"}</p>
          <Button
            onClick={async () => {
              try {
                const r = await auth.signOut();
                if (r.error) throw new Error(r.error.message);
                await client.cancelQueries();
                client.clear();
                ui.clear();
                location.assign(import.meta.env.BASE_URL + "login");
              } catch (e) {
                setError(e);
              }
            }}
          >
            Sign out
          </Button>
          <ErrorBox error={me.error || error} />
        </>
      )}
      {tab === "api" && (
        <>
          <KeySettings />
          <TavilyKeySettings />
        </>
      )}
      {tab === "models" && <ModelSettings />}
      {tab === "integrations" && <Webhooks />}
      {tab === "appearance" && (
        <>
          <h2>Appearance</h2>
          <Field label="Theme">
            <select
              value={ui.theme}
              onChange={(e) => ui.setTheme(e.target.value)}
            >
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </Field>
        </>
      )}
    </section>
  );
}

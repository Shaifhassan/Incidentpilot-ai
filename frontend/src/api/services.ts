import type { components } from "./schema";
import { request } from "./client";
export type Schema<K extends keyof components["schemas"]> =
  components["schemas"][K];
export const queryString = (
  values: Record<string, string | number | undefined>,
) => {
  const q = new URLSearchParams();
  Object.entries(values).forEach(([k, v]) => {
    if (v !== undefined && v !== "") q.set(k, String(v));
  });
  return q.toString();
};
export const api = {
  me: () => request<Schema<"UserOut">>("/auth/me"),
  settings: () => request<Schema<"SettingsOut">>("/settings"),
  saveSettings: (body: Schema<"SettingsPatch">) =>
    request<Schema<"SettingsOut">>("/settings", "PATCH", body),
  agents: () => request<Schema<"AgentSettingsOut">>("/settings/agents"),
  models: () => request<Schema<"ModelCatalogOut">>("/models"),
  info: () => request<Schema<"InfoOut">>("/info"),
  conversations: (offset = 0) =>
    request<Schema<"ConversationPage">>(
      `/conversations?limit=30&offset=${offset}`,
    ),
  conversation: (id: string) =>
    request<Schema<"ConversationDetail">>(`/conversations/${id}`),
  messages: (id: string, offset = 0) =>
    request<Schema<"MessagePage">>(
      `/conversations/${id}/messages?limit=100&offset=${offset}`,
    ),
  jobs: (id: string) =>
    request<Schema<"InvestigationPage">>(
      `/investigations?conversation_id=${id}&limit=100`,
    ),
  report: (id: string) =>
    request<Schema<"IncidentReport">>(`/investigations/${id}/result`),
  events: (id: string, after = 0) =>
    request<Schema<"EventPage">>(
      `/investigations/${id}/event-history?limit=500&after_sequence=${after}`,
    ),
};

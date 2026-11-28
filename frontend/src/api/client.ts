import { createAuthClient } from "better-auth/react";
import { jwtClient } from "better-auth/client/plugins";
export const mockMode =
  import.meta.env.DEV && import.meta.env.VITE_ENABLE_MOCK_API === "true";
export const apiBase =
  (import.meta.env.VITE_API_BASE_URL || "http://localhost:8080").replace(
    /\/$/,
    "",
  ) + "/api/v1";
export const auth = createAuthClient({
  baseURL: import.meta.env.VITE_BETTER_AUTH_URL || "http://localhost:3000",
  basePath: import.meta.env.VITE_BETTER_AUTH_BASE_PATH || "/api/auth",
  plugins: [jwtClient()],
});
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public code?: string,
  ) {
    super(message);
  }
}
export async function token() {
  const result = await auth.token();
  if (!result.data?.token) {
    window.dispatchEvent(new Event("session-expired"));
    throw new ApiError("Your session expired. Sign in again.", 401);
  }
  return result.data.token;
}
export async function transport(
  path: string,
  init: RequestInit = {},
  publicRequest = false,
): Promise<Response> {
  const send = async () =>
    fetch(apiBase + path, {
      ...init,
      headers: {
        ...Object.fromEntries(new Headers(init.headers)),
        ...(!publicRequest ? { Authorization: `Bearer ${await token()}` } : {}),
      },
    });
  let response = await send();
  if (response.status === 401 && !publicRequest) {
    await auth.getSession({ query: { disableCookieCache: true } });
    response = await send();
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    if (response.status === 401)
      window.dispatchEvent(new Event("session-expired"));
    throw new ApiError(
      data?.error?.message || `Request failed (${response.status}). Try again.`,
      response.status,
      data?.error?.code,
    );
  }
  return response;
}
export async function request<T>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await transport(
    path,
    {
      method,
      signal,
      headers:
        body && !(body instanceof FormData)
          ? { "Content-Type": "application/json" }
          : {},
      body:
        body instanceof FormData
          ? body
          : body !== undefined
            ? JSON.stringify(body)
            : undefined,
    },
    path === "/info",
  );
  return response.status === 204 ? (undefined as T) : response.json();
}
export async function download(path: string, filename: string) {
  const response = await transport(path);
  const url = URL.createObjectURL(await response.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

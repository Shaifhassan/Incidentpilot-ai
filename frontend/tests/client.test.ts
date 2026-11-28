import { beforeEach, describe, it, expect, vi } from "vitest";
const mocked = vi.hoisted(() => ({ token: vi.fn(), getSession: vi.fn() }));
vi.mock("better-auth/react", () => ({ createAuthClient: () => mocked }));
import { request, ApiError } from "../src/api/client";
beforeEach(() => {
  mocked.token.mockResolvedValue({ data: { token: "test-jwt" } });
  mocked.getSession.mockResolvedValue({ data: {} });
});
describe("authenticated API transport", () => {
  it("attaches bearer token and sends JSON without leaking it into URL", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ ok: true })));
    vi.stubGlobal("fetch", fetch);
    await request("/conversations", "POST", { title: "incident" });
    expect(fetch.mock.calls[0][0]).not.toContain("test-jwt");
    expect(fetch.mock.calls[0][1].headers.Authorization).toBe(
      "Bearer test-jwt",
    );
    expect(fetch.mock.calls[0][1].body).toBe('{"title":"incident"}');
  });
  it("keeps multipart boundary owned by browser", async () => {
    const fetch = vi.fn().mockResolvedValue(new Response("{}"));
    vi.stubGlobal("fetch", fetch);
    const form = new FormData();
    form.append("file", new File(["log"], "incident.log"));
    await request("/attachments", "POST", form);
    expect(fetch.mock.calls[0][1].headers["Content-Type"]).toBeUndefined();
    expect(fetch.mock.calls[0][1].body).toBe(form);
  });
  it("refreshes session once after 401 and surfaces backend error", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(new Response("{}", { status: 401 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: { message: "Expired", code: "token_expired" },
          }),
          { status: 401 },
        ),
      );
    vi.stubGlobal("fetch", fetch);
    await expect(request("/settings")).rejects.toBeInstanceOf(ApiError);
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(mocked.getSession).toHaveBeenCalledOnce();
  });
  it("supports no-content and public info without authentication", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
    );
    expect(await request("/attachments/a", "DELETE")).toBeUndefined();
    mocked.token.mockClear();
    await request("/info");
    expect(mocked.token).not.toHaveBeenCalled();
  });
});

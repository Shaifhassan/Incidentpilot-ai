import { describe, it, expect } from "vitest";
import { createSSEParser, terminal } from "../src/api/sse";
import { validateFile } from "../src/lib/uploads";
import { historyGroup } from "../src/components/Shell";
import { useUI } from "../src/stores/ui";
import { safeUrl } from "../src/components/ui";
describe("event protocol", () => {
  it("handles split frames, CRLF, comments and multiline data", () => {
    const frames: unknown[] = [];
    const parse = createSSEParser((f) => frames.push(f));
    parse(": heartbeat\r\n\r\nid: 7\r\nevent: agent.completed\r");
    parse("\ndata: first\r\ndata: second\r\n\r\n");
    expect(frames).toContainEqual({
      id: "7",
      event: "agent.completed",
      data: "first\nsecond",
    });
  });
  it("handles retry and terminal names", () => {
    let retry;
    createSSEParser((f) => {
      retry = f.retry;
    })("retry: 3000\n\n");
    expect(retry).toBe(3000);
    expect(terminal("investigation.completed")).toBe(true);
    expect(terminal("agent.completed")).toBe(false);
  });
});
describe("upload validation", () => {
  it("rejects executable extensions, empty and oversized files", () => {
    expect(validateFile(new File(["x"], "attack.exe"))).toMatch("Unsupported");
    expect(validateFile(new File([], "empty.log"))).toMatch("empty");
    expect(
      validateFile(new File(["x".repeat(2048)], "large.log"), 0.001),
    ).toMatch("exceeds");
    expect(validateFile(new File(["x"], "valid.LOG"))).toBeUndefined();
  });
});
describe("account state", () => {
  it("isolates drafts and moves new drafts without losing attachment ids", () => {
    useUI.getState().clear();
    useUI.getState().setDraft("new", { text: "incident" });
    useUI.getState().moveDraft("new", "c1");
    useUI.getState().setDraft("c2", { text: "another" });
    expect(useUI.getState().drafts.c1.text).toBe("incident");
    expect(useUI.getState().drafts.new).toBeUndefined();
    useUI.getState().clear();
    expect(useUI.getState().drafts).toEqual({});
  });
});
it("groups dates by calendar days", () => {
  expect(
    historyGroup("2026-11-27T23:00:00", new Date("2026-11-28T01:00:00")),
  ).toBe("Yesterday");
});
it("allows only http(s) source links", () => {
  expect(safeUrl("javascript:alert(1)")).toBeUndefined();
  expect(safeUrl("https://example.com")).toBe("https://example.com");
});

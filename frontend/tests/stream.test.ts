import { it, expect, vi } from "vitest";
const mocked = vi.hoisted(() => ({ transport: vi.fn() }));
vi.mock("../src/api/client", () => mocked);
import { streamEvents } from "../src/api/sse";
it("deduplicates replay and terminates on completion", async () => {
  const e = (sequence: number, event_type: string) =>
    `id: ${sequence}\nevent: ${event_type}\ndata: ${JSON.stringify({ sequence, event_type, message: "Public progress" })}\n\n`;
  mocked.transport.mockResolvedValue(
    new Response(
      e(1, "agent.started") +
        e(2, "agent.completed") +
        e(2, "agent.completed") +
        e(3, "investigation.completed"),
      { headers: { "Content-Type": "text/event-stream" } },
    ),
  );
  const onEvent = vi.fn();
  await streamEvents("job", 1, onEvent, vi.fn(), new AbortController().signal);
  expect(onEvent.mock.calls.map((c) => c[0].sequence)).toEqual([2, 3]);
  expect(mocked.transport.mock.calls[0][1].headers["Last-Event-ID"]).toBe("1");
});

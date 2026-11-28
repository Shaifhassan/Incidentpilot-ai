import { transport } from "./client";
import type { Schema } from "./services";
export type Frame = { id: string; event: string; data: string; retry?: number };
export function createSSEParser(onFrame: (frame: Frame) => void) {
  let buffer = "";
  return (chunk: string) => {
    buffer += chunk;
    buffer = buffer.replace(/\r\n/g, "\n");
    let end: number;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const raw = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const frame: Frame = { id: "", event: "message", data: "" };
      const data: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith(":")) continue;
        const colon = line.indexOf(":");
        const key = colon < 0 ? line : line.slice(0, colon);
        const value = (colon < 0 ? "" : line.slice(colon + 1)).replace(
          /^ /,
          "",
        );
        if (key === "data") data.push(value);
        if (key === "id") frame.id = value;
        if (key === "event") frame.event = value;
        if (key === "retry" && /^\d+$/.test(value)) frame.retry = Number(value);
      }
      frame.data = data.join("\n");
      onFrame(frame);
    }
  };
}
export function terminal(event: string) {
  return /^investigation\.(completed|failed|cancelled)$/.test(event);
}
export async function streamEvents(
  id: string,
  after: number,
  onEvent: (event: Schema<"EventOut">) => void,
  onState: (state: string) => void,
  signal: AbortSignal,
) {
  let sequence = after;
  let retry = 1000;
  while (!signal.aborted) {
    let done = false;
    const controller = new AbortController();
    const abort = () => controller.abort();
    signal.addEventListener("abort", abort, { once: true });
    let idle: ReturnType<typeof setTimeout> | undefined;
    try {
      onState(sequence ? "Reconnecting…" : "Connecting…");
      const response = await transport(`/investigations/${id}/events`, {
        headers: {
          Accept: "text/event-stream",
          "Last-Event-ID": String(sequence),
        },
        signal: controller.signal,
      });
      if (!response.headers.get("content-type")?.includes("text/event-stream"))
        throw new Error("Expected event stream");
      if (!response.body) throw new Error("Streaming unavailable");
      onState("Live");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      const parser = createSSEParser((frame) => {
        if (frame.retry) retry = Math.min(frame.retry, 30000);
        if (!frame.data) return;
        const event = JSON.parse(frame.data) as Schema<"EventOut">;
        if (!Number.isInteger(event.sequence) || event.sequence <= sequence)
          return;
        sequence = event.sequence;
        onEvent(event);
        if (terminal(event.event_type)) done = true;
      });
      try {
        while (!signal.aborted && !done) {
          clearTimeout(idle);
          idle = setTimeout(() => controller.abort(), 45000);
          const next = await reader.read();
          if (next.done) break;
          parser(decoder.decode(next.value, { stream: true }));
        }
      } finally {
        await reader.cancel().catch(() => {});
      }
      if (done) return;
    } catch (e) {
      if (signal.aborted) return;
      onState(
        e instanceof Error ? `Reconnecting: ${e.message}` : "Reconnecting…",
      );
    } finally {
      clearTimeout(idle);
      signal.removeEventListener("abort", abort);
      controller.abort();
    }
    await new Promise<void>((resolve) => {
      const end = () => {
        clearTimeout(timer);
        signal.removeEventListener("abort", end);
        resolve();
      };
      const timer = setTimeout(end, retry);
      signal.addEventListener("abort", end, { once: true });
    });
    retry = Math.min(retry * 2, 30000);
  }
}

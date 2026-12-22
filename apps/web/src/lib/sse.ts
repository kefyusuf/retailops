export interface SseEvent {
  id: number;
  event: string;
  data: unknown;
}

export interface StreamRunEventsOptions {
  runId: string;
  token: string;
  cursor?: number;
  onEvent: (event: SseEvent) => void;
  signal?: AbortSignal;
  maxRetries?: number;
  backoffMs?: (retry: number) => number;
  fetchFn?: typeof fetch;
  baseUrl?: string;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * Authenticated SSE over fetch streaming with cursor reconnect + dedupe.
 * Resolves when the server ends the stream (STREAM_END) or the signal aborts.
 */
export async function streamRunEvents(options: StreamRunEventsOptions): Promise<void> {
  const {
    runId,
    token,
    onEvent,
    signal,
    maxRetries = 5,
    backoffMs = (retry) => Math.min(5000, 250 * 2 ** retry),
    fetchFn = fetch,
    baseUrl = "",
  } = options;
  let cursor = options.cursor ?? 0;
  const seen = new Set<number>();
  let retries = 0;

  while (retries <= maxRetries) {
    if (signal?.aborted) return;
    try {
      const response = await fetchFn(`${baseUrl}/runs/${runId}/events?cursor=${cursor}`, {
        headers: { Authorization: `Bearer ${token}`, Accept: "text/event-stream" },
        signal,
      });
      if (!response.ok || !response.body) {
        throw new Error(`SSE request failed (${response.status})`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";
        for (const frame of frames) {
          if (!frame.trim()) continue;
          let id = -1;
          let event = "message";
          let dataText = "";
          for (const line of frame.split("\n")) {
            if (line.startsWith("id:")) id = Number(line.slice(3).trim());
            else if (line.startsWith("event:")) event = line.slice(6).trim();
            else if (line.startsWith("data:")) dataText += line.slice(5).trim();
          }
          if (event === "STREAM_END") return;
          if (id < 0 || seen.has(id)) continue;
          seen.add(id);
          cursor = Math.max(cursor, id);
          let data: unknown = dataText;
          try {
            data = JSON.parse(dataText);
          } catch {
            // leave raw text
          }
          onEvent({ id, event, data });
          if (signal?.aborted) return;
        }
      }
      // Closed without STREAM_END: if aborted we're done; otherwise treat as drop.
      if (signal?.aborted) return;
      throw new Error("stream ended");
    } catch (err) {
      if (signal?.aborted) return;
      if (retries >= maxRetries) throw err;
      await sleep(backoffMs(retries));
      retries += 1;
    }
  }
}

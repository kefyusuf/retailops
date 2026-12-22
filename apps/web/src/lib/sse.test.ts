import { describe, expect, it, vi } from "vitest";

import { streamRunEvents } from "./sse";

function streamResponse(chunks: string[], opts: { failAfter?: boolean } = {}): Response {
  const encoder = new TextEncoder();
  let index = 0;
  const reader = {
    read: async () => {
      if (index < chunks.length) {
        const value = encoder.encode(chunks[index]);
        index += 1;
        return { done: false, value };
      }
      if (opts.failAfter) {
        index += 1;
        throw new Error("connection dropped");
      }
      return { done: true, value: undefined };
    },
  };
  return {
    ok: true,
    status: 200,
    body: { getReader: () => reader },
  } as unknown as Response;
}

describe("streamRunEvents", () => {
  it("reconnects with cursor and dedupes replayed events", async () => {
    const seen: number[] = [];
    const controller = new AbortController();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        streamResponse(['id: 1\nevent: RUN_STARTED\ndata: {"status":"RUNNING"}\n\n'], {
          failAfter: true,
        }),
      )
      .mockResolvedValueOnce(
        streamResponse([
          'id: 1\nevent: RUN_STARTED\ndata: {"status":"RUNNING"}\n\n',
          'id: 2\nevent: RUN_COMPLETED\ndata: {"status":"COMPLETED"}\n\n',
        ]),
      );
    vi.stubGlobal("fetch", fetchMock);

    await streamRunEvents({
      runId: "run_1",
      token: "token-123",
      onEvent: (event) => {
        seen.push(event.id);
        if (event.id === 2) controller.abort();
      },
      signal: controller.signal,
      backoffMs: () => 0,
      maxRetries: 3,
    });

    expect(seen).toEqual([1, 2]);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const secondUrl = String(fetchMock.mock.calls[1][0]);
    expect(secondUrl).toContain("cursor=1");
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer token-123");
  });

  it("stops without reconnecting when the server ends the stream", async () => {
    const seen: number[] = [];
    const fetchMock = vi.fn().mockResolvedValue(
      streamResponse([
        'id: 1\nevent: RUN_STARTED\ndata: {"status":"RUNNING"}\n\n',
        'event: STREAM_END\ndata: {"status":"REJECTED"}\n\n',
      ]),
    );
    await streamRunEvents({
      runId: "run_1",
      token: "t",
      onEvent: (event) => seen.push(event.id),
      backoffMs: () => 0,
      maxRetries: 2,
      fetchFn: fetchMock,
    });
    expect(seen).toEqual([1]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

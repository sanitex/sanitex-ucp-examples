import { describe, expect, it, vi, afterEach } from "vitest";

// The client must never hang on a stalled upstream (the 2026-08-11 incident:
// POST /checkout-sessions stalls left renders hanging until the hosting layer
// 503ed the whole origin). These tests pin the deadline behavior.

vi.mock("./store-context", () => ({
  currentStore: async () => ({ key: "epromo", agentProfile: "https://example.test/.well-known/ucp" }),
}));
vi.mock("./discovery", () => ({
  getShoppingBaseUrl: async () => "https://ucp.example.test",
}));

import { ucpRequest, UcpError } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ucpRequest deadlines", () => {
  it("times out a stalled upstream with a typed UcpError(504)", async () => {
    // A fetch that never settles unless the abort signal fires.
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: unknown, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener("abort", () =>
              reject(init.signal!.reason),
            );
          }),
      ),
    );

    const err = await ucpRequest("/checkout-sessions", {
      method: "POST",
      body: {},
      timeoutMs: 50,
    }).catch((e: unknown) => e);

    expect(err).toBeInstanceOf(UcpError);
    expect((err as UcpError).status).toBe(504);
    expect((err as UcpError).code).toBe("upstream_timeout");
  });

  it("passes an abort signal to every request", async () => {
    const fetchMock = vi.fn(async () =>
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await ucpRequest("/carts/abc", {});

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });
});

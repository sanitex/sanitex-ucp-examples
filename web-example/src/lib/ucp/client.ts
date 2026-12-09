// Low-level UCP REST client. Injects the headers every shopping call requires:
//   UCP-Agent: profile="…"   (RFC 8941 dictionary)
//   Request-Id, Idempotency-Key (UUIDs; the latter on mutations)
//   Authorization: Bearer <access_token>   (absent for an Officeday guest)
// and normalises the UCP error envelope into typed errors.
//
// The store is resolved from the request context unless passed explicitly —
// it decides the REST base URL (discovery) and the UCP-Agent profile.

import type { StoreConfig } from "./env";
import { getShoppingBaseUrl } from "./discovery";
import { currentStore } from "./store-context";
import type { Message } from "./types";

export class UcpError extends Error {
  status: number;
  code?: string;
  messages: Message[];
  continueUrl?: string;
  constructor(status: number, message: string, opts?: {
    code?: string;
    messages?: Message[];
    continueUrl?: string;
  }) {
    super(message);
    this.name = "UcpError";
    this.status = status;
    this.code = opts?.code;
    this.messages = opts?.messages ?? [];
    this.continueUrl = opts?.continueUrl;
  }
}

/** 401 — token missing/expired/invalid (UCP `identity_required`). */
export class UcpAuthError extends UcpError {
  constructor(message = "identity_required", messages?: Message[]) {
    super(401, message, { code: "identity_required", messages });
    this.name = "UcpAuthError";
  }
}

/** 403 — valid token, missing scope (UCP `insufficient_scope`). */
export class UcpScopeError extends UcpError {
  constructor(message = "insufficient_scope", messages?: Message[]) {
    super(403, message, { code: "insufficient_scope", messages });
    this.name = "UcpScopeError";
  }
}

export interface UcpRequestInit {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  accessToken?: string;
  /** Mutating requests get an Idempotency-Key. Defaults from method. */
  idempotencyKey?: string;
  acceptLanguage?: string;
  /** Forwarded to fetch caching; defaults to no-store for personalised data. */
  cache?: RequestCache;
  /** Upper bound for the whole request; defaults to REQUEST_TIMEOUT_MS. */
  timeoutMs?: number;
  /** Which store to call; defaults to the store of the current request. */
  store?: StoreConfig;
}

/**
 * Every UCP call gets a hard deadline. Without one, a UCP latency spike leaves
 * server renders hanging for undici's 5-minute default — requests pile up and
 * the hosting layer starts 503ing the WHOLE origin (observed live 2026-08-11:
 * bursts of Cloudflare-served 503s on /checkout/new and /product/* whenever
 * POST /checkout-sessions stalled). A bounded failure becomes a typed
 * UcpError(504) that pages already handle gracefully (e.g. /checkout/new
 * bounces back to the cart).
 */
const REQUEST_TIMEOUT_MS = 20_000;

function buildHeaders(init: UcpRequestInit, method: string, store: StoreConfig): Headers {
  const h = new Headers();
  h.set("Accept", "application/json");
  h.set("Accept-Language", init.acceptLanguage ?? "lt");
  // Linked calls MUST name the profile the client was registered with. An
  // anonymous (Officeday guest) call may omit it — and must, when the profile
  // is not an absolute https URL (local dev): the host rejects
  // `http://localhost:…` for guests with 400 "profile must be an absolute https URL".
  if (init.accessToken || /^https:\/\//i.test(store.agentProfile)) {
    h.set("UCP-Agent", `profile="${store.agentProfile}"`);
  }
  h.set("Request-Id", crypto.randomUUID());
  if (method !== "GET") {
    h.set("Content-Type", "application/json");
    h.set("Idempotency-Key", init.idempotencyKey ?? crypto.randomUUID());
  }
  if (init.accessToken) {
    h.set("Authorization", `Bearer ${init.accessToken}`);
  }
  return h;
}

/**
 * Perform a UCP REST call. Returns parsed JSON of type T, or throws a typed
 * UcpError (UcpAuthError / UcpScopeError for 401/403).
 */
export async function ucpRequest<T>(
  path: string,
  init: UcpRequestInit = {},
): Promise<T> {
  const method = init.method ?? "GET";
  const store = init.store ?? (await currentStore());
  const base = await getShoppingBaseUrl(store);
  const url = `${base}${path}`;
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers: buildHeaders(init, method, store),
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
      cache: init.cache ?? "no-store",
      signal: AbortSignal.timeout(init.timeoutMs ?? REQUEST_TIMEOUT_MS),
    });
  } catch (e) {
    if (e instanceof DOMException && (e.name === "TimeoutError" || e.name === "AbortError")) {
      throw new UcpError(
        504,
        `UCP request timed out: ${method} ${path} (> ${init.timeoutMs ?? REQUEST_TIMEOUT_MS} ms)`,
        { code: "upstream_timeout" },
      );
    }
    throw e;
  }

  const text = await res.text();
  const data = text ? safeJson(text) : undefined;

  if (!res.ok) {
    const { code, messages, continueUrl } = parseErrorEnvelope(data);
    const human =
      messages.find((m) => m.content)?.content ??
      `UCP request failed: ${method} ${path} → ${res.status}`;
    if (res.status === 401 || code === "identity_required") {
      throw new UcpAuthError(human, messages);
    }
    if (res.status === 403 || code === "insufficient_scope") {
      throw new UcpScopeError(human, messages);
    }
    throw new UcpError(res.status, human, { code, messages, continueUrl });
  }

  // Officeday answers "cart/checkout not found or expired" as a 200 with an
  // error envelope (no existence oracle). Surface it as a 404 UcpError so
  // callers treat it like the missing resource it is.
  if (isNotFoundEnvelope(data)) {
    const { messages, code } = parseErrorEnvelope(data);
    throw new UcpError(404, messages.find((m) => m.content)?.content ?? "not_found", {
      code: code ?? "not_found",
      messages,
    });
  }

  return data as T;
}

function isNotFoundEnvelope(data: unknown): boolean {
  const obj = data as { id?: unknown; messages?: Message[] } | undefined;
  if (!obj || typeof obj !== "object" || Array.isArray(obj.messages) === false) return false;
  if (obj.id) return false;
  return obj.messages!.some((m) => m.code === "not_found" && m.type === "error");
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

function parseErrorEnvelope(data: unknown): {
  code?: string;
  messages: Message[];
  continueUrl?: string;
} {
  const obj = (data ?? {}) as {
    messages?: Message[];
    continue_url?: string;
    error?: string;
    error_description?: string;
  };
  const messages = Array.isArray(obj.messages) ? obj.messages : [];
  const code = messages.find((m) => m.code)?.code ?? obj.error;
  if (obj.error_description && messages.length === 0) {
    messages.push({ type: "error", content: obj.error_description, code: obj.error });
  }
  return { code, messages, continueUrl: obj.continue_url };
}

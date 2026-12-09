// Guard against a broad `.catch(fallback)` swallowing Next.js control-flow signals.
//
// `redirect()` and `notFound()` do NOT return — they THROW a special error whose
// `digest` is a string beginning with "NEXT_" (e.g. "NEXT_REDIRECT;replace;/x;307;",
// "NEXT_NOT_FOUND", "NEXT_HTTP_ERROR_FALLBACK;404"). Next relies on that throw
// propagating up to the framework to perform the navigation.
//
// Our RSC reads (`ucpRead`) redirect to the token-refresh route when the access
// token is stale. If the caller wraps such a read in `.catch(() => fallback)` to
// tolerate genuine failures, that same catch ALSO eats the refresh redirect — so
// instead of refreshing the session the page silently renders the empty fallback
// (this is what made /account show "Kontekstų nerasta." on an expired token, until
// an unrelated action happened to refresh the token as a side effect).
//
// Call this FIRST inside every `.catch` handler that wraps a redirect-capable
// (ucpRead) call, so control-flow errors propagate while real errors fall back.
export function rethrowControlFlow(e: unknown): void {
  const digest = (e as { digest?: unknown } | null | undefined)?.digest;
  if (typeof digest === "string" && digest.startsWith("NEXT_")) throw e;
}

// Stateless session: the merchant's tokens sealed inside an encrypted,
// httpOnly cookie (AES-256-GCM via jose `dir`). Because refresh tokens ROTATE,
// the cookie MUST be re-written on every refresh — which is only possible
// inside a route handler / server action. RSC reads are therefore read-only.
//
// One session cookie per store (av_session_epromo / av_session_officeday).

import { cookies } from "next/headers";
import { EncryptJWT, jwtDecrypt } from "jose";
import { createHash } from "node:crypto";
import { env, type StoreConfig } from "./env";
import { cookieNames } from "./cookies";
import { currentStore } from "./store-context";

// Refresh proactively when the access token is within this window of expiry.
const REFRESH_SKEW_MS = 60 * 1000;

export interface Session {
  access_token: string;
  refresh_token: string;
  /** Absolute access-token expiry, ms since epoch. */
  expires_at: number;
  scope: string;
  sub?: string;
  /** Active identity context id (b2c address / b2b channel), if switched. */
  context_id?: string;
  /** Active context type, for UI affordances (payment handler filtering etc.). */
  context_type?: "b2c" | "b2b";
  /** Human label of the active context (address / channel) — shown in the header. */
  context_label?: string;
  /** Delivery address line of the active context — shown under the label. */
  context_address?: string;
}

// 32-byte key derived from the configured secret.
const key = createHash("sha256").update(env.sessionSecret).digest();

export async function sealSession(s: Session): Promise<string> {
  return await new EncryptJWT({ ...s })
    .setProtectedHeader({ alg: "dir", enc: "A256GCM" })
    .setIssuedAt()
    .setExpirationTime("30d")
    .encrypt(key);
}

export async function openSession(token: string): Promise<Session | null> {
  try {
    const { payload } = await jwtDecrypt(token, key);
    const p = payload as unknown as Session;
    if (!p.access_token || !p.refresh_token) return null;
    return p;
  } catch {
    return null;
  }
}

/** Read the current session (works in RSC, route handlers, and middleware). */
export async function getSession(store?: StoreConfig): Promise<Session | null> {
  const s = store ?? (await currentStore());
  const raw = (await cookies()).get(cookieNames(s.key).session)?.value;
  if (!raw) return null;
  return openSession(raw);
}

export function cookieOptions(maxAge: number) {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: env.appBaseUrl.startsWith("https"),
    path: "/",
    maxAge,
  };
}

/** Write the session cookie. Only valid in a route handler / server action. */
export async function setSessionCookie(s: Session, store?: StoreConfig): Promise<void> {
  const st = store ?? (await currentStore());
  const value = await sealSession(s);
  (await cookies()).set(cookieNames(st.key).session, value, cookieOptions(60 * 60 * 24 * 30));
}

export async function clearSessionCookie(store?: StoreConfig): Promise<void> {
  const st = store ?? (await currentStore());
  const names = cookieNames(st.key);
  const jar = await cookies();
  jar.delete(names.session);
  jar.delete(names.cart);
  jar.delete(names.orders);
}

export function accessTokenExpired(s: Session): boolean {
  return Date.now() >= s.expires_at - REFRESH_SKEW_MS;
}

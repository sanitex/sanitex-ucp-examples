import { listContexts, getAccountCredit } from "@/lib/ucp/contexts";
import { getSession } from "@/lib/ucp/session";
import { fetchUserInfo } from "@/lib/ucp/auth";
import { currentStore } from "@/lib/ucp/store-context";
import { rethrowControlFlow } from "@/lib/ucp/redirect";
import { ContextSwitcher } from "@/components/ContextSwitcher";
import { formatPrice } from "@/lib/ucp/money";
import type { IdentityContext } from "@/lib/ucp/types";

export const dynamic = "force-dynamic";

export default async function AccountPage() {
  const store = await currentStore();
  // listContexts() runs first; if the token is stale it redirects through the
  // refresh route, so the session read afterwards is fresh.
  const { contexts } = await listContexts().catch((e) => {
    rethrowControlFlow(e); // let the stale-token refresh redirect through
    return { contexts: [] as IdentityContext[] };
  });
  const session = await getSession(store);
  const userinfo = session
    ? await fetchUserInfo(store, session.access_token).catch(() => null)
    : null;

  const current = contexts.find((c) => c.is_current);
  const credit = current?.type === "b2b" ? await getAccountCredit(store) : null;

  const displayName =
    userinfo?.name ||
    [userinfo?.given_name, userinfo?.family_name].filter(Boolean).join(" ") ||
    userinfo?.email ||
    "Naudotojas";

  return (
    <div className="mx-auto max-w-3xl px-4 py-6">
      <h1 className="mb-4 text-xl font-semibold text-gray-800">Paskyra</h1>

      {/* Profile */}
      <section className="mb-6 rounded-xl border border-gray-100 bg-white p-5">
        <div className="flex items-center gap-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-100 text-xl text-brand-700">
            👤
          </div>
          <div>
            <p className="font-medium text-gray-800">{displayName}</p>
            {userinfo?.email && <p className="text-sm text-gray-500">{userinfo.email}</p>}
            {current && (
              <p className="mt-1 text-xs">
                <span className="rounded-full bg-brand-50 px-2 py-0.5 font-medium text-brand-700">
                  {current.type === "b2b" ? "Įmonės kanalas" : "Asmeninis"} ·{" "}
                  {current.label ?? current.id}
                </span>
              </p>
            )}
          </div>
        </div>
        <p className="mt-3 text-xs text-gray-400">
          {store.brand} paskyra · prisijungta per {store.storefrontName}
        </p>
        <a
          href={store.href("/logout")}
          className="mt-2 inline-block text-sm text-gray-500 hover:text-red-500"
        >
          Atsijungti
        </a>
      </section>

      {/* B2B credit (ePromo only — Officeday exposes no credit endpoint) */}
      {credit && (
        <section className="mb-6 rounded-xl border border-gray-100 bg-white p-5">
          <h2 className="mb-3 text-sm font-semibold text-gray-800">Įmonės kreditas</h2>
          <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
            <Stat label="Kredito limitas" value={formatPrice(credit.credit_limit)} />
            <Stat label="Panaudota" value={formatPrice(credit.credit_balance)} />
            <Stat label="Liko" value={formatPrice(credit.credit_remaining)} highlight />
          </div>
          {credit.credit_blocked && (
            <p className="mt-3 rounded-lg bg-red-50 p-2 text-xs text-red-700">
              ⚠ Kredito sąskaita užblokuota tolesniems užsakymams.
            </p>
          )}
        </section>
      )}

      {/* Context switcher */}
      <section className="rounded-xl border border-gray-100 bg-white p-5">
        <h2 className="mb-1 text-sm font-semibold text-gray-800">Pristatymo kontekstas</h2>
        <p className="mb-4 text-xs text-gray-500">
          Perjunkite tarp asmeninių adresų (B2C) ir įmonės kanalų (B2B). Keičiasi
          kainos, asortimentas ir apmokėjimo būdai.
        </p>
        {contexts.length > 0 ? (
          <ContextSwitcher contexts={contexts} />
        ) : (
          <p className="text-sm text-gray-500">Kontekstų nerasta.</p>
        )}
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  highlight,
}: {
  label: string;
  value: string;
  highlight?: boolean;
}) {
  return (
    <div className="rounded-lg bg-gray-50 p-3">
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`font-semibold ${highlight ? "text-brand-700" : "text-gray-800"}`}>
        {value}
      </p>
    </div>
  );
}

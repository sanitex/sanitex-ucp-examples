import Link from "next/link";
import { STORES, STORE_KEYS, storeHref } from "@/lib/stores";

export const dynamic = "force-static";

const FEATURES: Record<string, string[]> = {
  epromo: [
    "Prisijungimas būtinas (OAuth 2.0 + PKCE)",
    "B2C adresai ir B2B įmonės kanalai",
    "Kredito sąskaita, min. užsakymas, nemokamas pristatymas",
    "SEB banko nuoroda ir mokėjimas su atidėjimu",
  ],
  officeday: [
    "Apsipirkimas be prisijungimo (svečias)",
    "Nuolaidų kodai (dev.ucp.shopping.discount)",
    "Dovanos už akcijas ir laikmenos mokestis prekės kainoje",
    // Two things this list used to promise that the protocol does not give:
    // a gift card cannot be redeemed over UCP (its balance is only REFLECTED as a
    // total when the merchant has already applied it), and a delivery day picked
    // here does not travel with the handoff — the link carries the basket id alone.
    "Prisijungus — pristatymo dienos pasirinkimas; svečiui — krepšelio perdavimas į officeday.lt",
  ],
};

// Landing page: choose which merchant's UCP the storefront should talk to.
export default function LandingPage() {
  return (
    <div className="mx-auto flex w-full max-w-4xl flex-1 flex-col justify-center px-4 py-12">
      <header className="text-center">
        <p className="text-sm font-semibold uppercase tracking-wide text-gray-500">
          Universal Commerce Protocol
        </p>
        <h1 className="mt-2 text-3xl font-bold text-gray-900 sm:text-4xl">
          UCP <span className="text-accent-500">Example</span> Store
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-gray-600">
          Viena pirkėjo platforma, dvi parduotuvės. Pasirinkite, per kurio pardavėjo UCP
          norite apsipirkti — kiekviena veikia su savo OAuth klientu, katalogu ir
          apmokėjimo būdais.
        </p>
      </header>

      <div className="mt-10 grid grid-cols-1 gap-5 sm:grid-cols-2">
        {STORE_KEYS.map((key) => {
          const s = STORES[key];
          return (
            <Link
              key={key}
              href={storeHref(key)}
              data-store={key}
              className="group flex flex-col rounded-2xl border border-gray-200 bg-white p-6 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md"
            >
              <div className="flex items-center gap-3">
                <span className="text-4xl" aria-hidden>{s.emoji}</span>
                <div>
                  <h2 className="text-xl font-bold text-brand-700">{s.brand}</h2>
                  <p className="text-sm text-gray-500">{s.tagline}</p>
                </div>
              </div>
              <ul className="mt-4 space-y-1.5 text-sm text-gray-600">
                {FEATURES[key].map((f) => (
                  <li key={f} className="flex gap-2">
                    <span className="text-brand-500" aria-hidden>✓</span>
                    <span>{f}</span>
                  </li>
                ))}
              </ul>
              <span className="mt-6 inline-block rounded-lg bg-brand-600 px-4 py-2.5 text-center font-semibold text-white group-hover:bg-brand-700">
                Eiti į {s.brand} parduotuvę →
              </span>
              <span className="mt-2 text-center text-xs text-gray-400">
                {storeHref(key)} · {s.vendorNs}.*
              </span>
            </Link>
          );
        })}
      </div>

      <footer className="mt-12 text-center text-xs text-gray-400">
        Abi parduotuvės naudoja tą patį <code>/.well-known/ucp</code> profilį ir{" "}
        <code>/callback</code>.
      </footer>
    </div>
  );
}

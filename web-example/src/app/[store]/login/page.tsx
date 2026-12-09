import Link from "next/link";
import { currentStore } from "@/lib/ucp/store-context";

export const dynamic = "force-dynamic";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ return?: string; error?: string }>;
}) {
  const store = await currentStore();
  const sp = await searchParams;
  const returnTo = sp.return && sp.return.startsWith("/") ? sp.return : store.href("/");
  const startUrl = `${store.href("/api/auth/login")}?return=${encodeURIComponent(returnTo)}`;

  return (
    <div className="mx-auto flex min-h-[70vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <div className="text-5xl" aria-hidden>{store.emoji}</div>
      <h1 className="mt-4 text-2xl font-bold text-brand-700">
        UCP <span className="text-accent-500">Example</span>
        <span className="text-brand-400"> Store</span>
      </h1>
      <p className="mt-1 text-sm font-medium text-gray-500">{store.brand}</p>
      <p className="mt-3 text-gray-600">
        Prisijunkite su {store.brand} paskyra, kad pamatytumėte savo kainas,
        asortimentą ir galėtumėte užsisakyti.
      </p>

      {sp.error && (
        <p className="mt-4 w-full rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {sp.error}
        </p>
      )}

      <a
        href={startUrl}
        className="mt-6 w-full rounded-lg bg-brand-600 px-6 py-3 font-semibold text-white hover:bg-brand-700"
      >
        Prisijungti su {store.brand}
      </a>

      {store.allowsGuest && (
        <Link
          href={store.href("/")}
          className="mt-3 w-full rounded-lg border border-gray-300 bg-white px-6 py-3 font-medium text-gray-700 hover:bg-gray-50"
        >
          Tęsti kaip svečias
        </Link>
      )}

      <p className="mt-4 text-xs text-gray-400">
        Saugus prisijungimas per {store.brand} (OAuth 2.0 + PKCE). Slaptažodžio
        nematome — autentifikacija vyksta {store.storefrontName} svetainėje.
      </p>
      <Link href="/" className="mt-6 text-xs text-gray-400 hover:text-gray-600">
        ← Kita parduotuvė
      </Link>
    </div>
  );
}

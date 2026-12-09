import Link from "next/link";
import { getSession } from "@/lib/ucp/session";
import { hasWishlist } from "@/lib/ucp/wishlist";
import { fetchContextsWithToken, contextLabel } from "@/lib/ucp/contexts";
import { currentStore } from "@/lib/ucp/store-context";
import { SearchBar } from "./SearchBar";
import { MiniCart } from "./MiniCart";
import { ContextMenu } from "./ContextMenu";

export async function Header() {
  const store = await currentStore();
  const session = await getSession(store);
  const wishlistOn = !!session && (await hasWishlist(store));

  // Active context for the header badge. We keep label+address in the session
  // for instant display, but resolve them once if missing (e.g. legacy session
  // created before the address was stored). No persistence here — RSC can't set
  // cookies; the next context switch / login fills the session.
  let ctxLabel = session?.context_label;
  let ctxAddress = session?.context_address;
  let ctxType = session?.context_type;
  if (session && !ctxAddress) {
    try {
      const { contexts } = await fetchContextsWithToken(store, session.access_token);
      const current =
        contexts.find((c) => c.is_current) ??
        contexts.find((c) => c.id === session.context_id) ??
        contexts[0];
      if (current) {
        ctxLabel = ctxLabel ?? contextLabel(current);
        ctxAddress = current.address ?? undefined;
        ctxType = ctxType ?? current.type;
      }
    } catch {
      // Non-fatal: badge falls back to whatever the session has.
    }
  }

  const loginHref = `${store.href("/login")}`;

  return (
    <header className="sticky top-0 z-30 bg-white border-b border-brand-100 shadow-sm">
      <div className="mx-auto max-w-7xl px-4">
        <div className="flex items-center gap-4 py-3">
          <Link href={store.href("/")} className="flex items-center gap-2 shrink-0">
            <span className="text-2xl" aria-hidden>{store.emoji}</span>
            <span className="font-bold text-lg leading-tight text-brand-700">
              UCP <span className="text-accent-500">Example</span>
              <span className="text-brand-400"> Store</span>
              <span className="block text-[10px] font-semibold uppercase tracking-wide text-gray-400">
                {store.brand}
              </span>
            </span>
          </Link>

          <div className="flex-1 max-w-2xl">
            <SearchBar placeholder={store.searchPlaceholder} />
          </div>

          <nav className="flex items-center gap-1 sm:gap-3 shrink-0 text-sm">
            {session ? (
              <>
                <ContextMenu
                  currentLabel={ctxLabel}
                  currentAddress={ctxAddress}
                  currentType={ctxType}
                />
                {wishlistOn && (
                  <Link
                    href={store.href("/wishlist")}
                    className="hidden sm:inline px-2 py-1 text-brand-700 hover:text-brand-900"
                  >
                    ♡ Norų sąrašas
                  </Link>
                )}
                <Link
                  href={store.href("/orders")}
                  className="hidden sm:inline px-2 py-1 text-brand-700 hover:text-brand-900"
                >
                  Užsakymai
                </Link>
                <Link
                  href={store.href("/account")}
                  className="px-2 py-1 text-brand-700 hover:text-brand-900"
                >
                  Paskyra
                </Link>
                <a
                  href={store.href("/logout")}
                  className="hidden sm:inline px-2 py-1 text-gray-500 hover:text-gray-800"
                >
                  Atsijungti
                </a>
                <MiniCart />
              </>
            ) : (
              <>
                {store.allowsGuest && (
                  <span className="hidden md:inline rounded-full bg-gray-100 px-2.5 py-1 text-xs text-gray-600">
                    Perkate kaip svečias
                  </span>
                )}
                <Link
                  href={loginHref}
                  className="px-3 py-2 rounded-md bg-brand-600 text-white font-medium hover:bg-brand-700"
                >
                  Prisijungti su {store.brand}
                </Link>
                {store.allowsGuest && <MiniCart />}
              </>
            )}
          </nav>
        </div>

        {/* Category strip */}
        <nav className="hidden md:flex items-center gap-4 pb-2 overflow-x-auto text-sm text-gray-600">
          {store.categories.map((c) => (
            <Link
              key={c.term}
              href={store.href(`/search?q=${encodeURIComponent(c.term)}`)}
              className="whitespace-nowrap hover:text-brand-700"
            >
              {c.label}
            </Link>
          ))}
          <Link href="/" className="ml-auto whitespace-nowrap text-xs text-gray-400 hover:text-gray-600">
            Kita parduotuvė ↗
          </Link>
        </nav>
      </div>
    </header>
  );
}

import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { CartCountProvider } from "@/components/CartCountProvider";
import { StoreProvider } from "@/components/StoreProvider";
import { getSession } from "@/lib/ucp/session";
import { loadCart } from "@/lib/ucp/cart";
import { storeConfig } from "@/lib/ucp/env";
import { isStoreKey, STORES } from "@/lib/stores";

type Params = Promise<{ store: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { store } = await params;
  if (!isStoreKey(store)) return {};
  const s = STORES[store];
  return {
    title: `UCP Example Store — ${s.brand}`,
    description: `Pavyzdinė parduotuvė, demonstruojanti darbą su ${s.brand} UCP (Universal Commerce Protocol).`,
  };
}

// The storefront chrome for one store. `data-store` scopes the theme (see
// globals.css) and the StoreProvider lets client components build in-store URLs.
export default async function StoreLayout({
  children,
  params,
}: Readonly<{ children: React.ReactNode; params: Params }>) {
  const { store: key } = await params;
  if (!isStoreKey(key)) notFound();
  const store = storeConfig(key);

  const session = await getSession(store);
  // A guest-friendly store shows the anonymous basket too.
  const cart = session || store.allowsGuest ? await loadCart(store) : null;
  const cartCount = cart?.line_items?.reduce((n, li) => n + li.quantity, 0) ?? 0;

  return (
    <div data-store={key} className="flex min-h-screen flex-1 flex-col bg-[var(--page)]">
      <StoreProvider storeKey={key}>
        <CartCountProvider serverCount={cartCount}>
          <Header />
          <main className="flex-1 w-full">{children}</main>
          <Footer />
        </CartCountProvider>
      </StoreProvider>
    </div>
  );
}

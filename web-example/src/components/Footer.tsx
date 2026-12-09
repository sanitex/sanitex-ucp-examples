import { currentStore } from "@/lib/ucp/store-context";

export async function Footer() {
  const store = await currentStore();
  return (
    <footer className="mt-12 border-t border-brand-100 bg-white">
      <div className="mx-auto max-w-7xl px-4 py-8 text-sm text-gray-500">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p>
            <span className="font-semibold text-brand-700">UCP Example Store</span>{" "}
            — pavyzdinė parduotuvė kurta su {store.brand} UCP.
          </p>
          <p>
            Prekės ir kainos tiekiamos per {store.brand} UCP ·{" "}
            <span className="font-mono text-xs">{store.vendorNs}.*</span>
          </p>
        </div>
      </div>
    </footer>
  );
}

// Shown while the checkout is being created (/checkout/new) and while the
// checkout page (/checkout/[id]) fetches its data.
export default function CheckoutLoading() {
  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <div className="mb-4 h-7 w-48 animate-pulse rounded bg-gray-200" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          {[0, 1, 2].map((i) => (
            <div key={i} className="rounded-xl border border-gray-100 bg-white p-5">
              <div className="mb-4 h-4 w-32 animate-pulse rounded bg-gray-200" />
              <div className="space-y-2">
                <div className="h-10 animate-pulse rounded-lg bg-gray-100" />
                <div className="h-10 animate-pulse rounded-lg bg-gray-100" />
                <div className="h-10 w-2/3 animate-pulse rounded-lg bg-gray-100" />
              </div>
            </div>
          ))}
        </div>
        <div className="space-y-4">
          <div className="rounded-xl border border-gray-100 bg-white p-5">
            <div className="mb-4 h-4 w-24 animate-pulse rounded bg-gray-200" />
            <div className="space-y-3">
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className="h-6 animate-pulse rounded bg-gray-100" />
              ))}
              <div className="mt-3 h-7 animate-pulse rounded bg-gray-200" />
            </div>
          </div>
          <div className="flex items-center justify-center gap-2 py-4 text-sm text-gray-400">
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-300 border-t-transparent" />
            Ruošiamas atsiskaitymas…
          </div>
        </div>
      </div>
    </div>
  );
}

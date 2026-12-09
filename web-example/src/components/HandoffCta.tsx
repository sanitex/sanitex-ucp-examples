// Officeday storefront handoff (lt.officeday.ucp.checkout.storefront_handoff):
// `continue_url` opens THIS basket in the officeday.lt checkout, where the buyer
// signs in or continues as a guest, picks a delivery day and pays. The
// storefront shows the UCP basket next to the buyer's own without replacing it.
export function HandoffCta({
  url,
  storefrontName,
  primary = false,
  title,
  text,
}: {
  url: string;
  storefrontName: string;
  primary?: boolean;
  title?: string;
  text?: string;
}) {
  return (
    <div
      className={`rounded-xl border p-4 text-sm ${
        primary ? "border-brand-200 bg-brand-50" : "border-gray-100 bg-white"
      }`}
    >
      <p className="font-semibold text-gray-800">
        {title ?? `Užbaigti ${storefrontName} svetainėje`}
      </p>
      <p className="mt-1 text-xs text-gray-600">
        {text ??
          `Krepšelis perduodamas į ${storefrontName} atsiskaitymą tokiu pavidalu, koks yra čia (UCP continue_url).`}
      </p>
      <a
        href={url}
        target="_blank"
        rel="noreferrer"
        className={`mt-3 block rounded-lg px-4 py-2.5 text-center font-semibold ${
          primary
            ? "bg-brand-600 text-white hover:bg-brand-700"
            : "border border-brand-300 bg-white text-brand-700 hover:bg-brand-50"
        }`}
      >
        Atidaryti {storefrontName} ↗
      </a>
    </div>
  );
}

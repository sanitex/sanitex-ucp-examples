"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useStore } from "./StoreProvider";

// UCP catalog search has no server-side sort parameter (relevance only), so
// this re-orders the CURRENT result page client-side. Labelled honestly.
const OPTIONS = [
  { value: "relevance", label: "Pagal aktualumą" },
  { value: "price_asc", label: "Pigiausios viršuje" },
  { value: "price_desc", label: "Brangiausios viršuje" },
  { value: "name", label: "Pavadinimas (A–Z)" },
];

export function SortSelect() {
  const router = useRouter();
  const params = useSearchParams();
  const store = useStore();
  const current = params.get("sort") ?? "relevance";

  function change(e: React.ChangeEvent<HTMLSelectElement>) {
    const next = new URLSearchParams(params.toString());
    if (e.target.value === "relevance") next.delete("sort");
    else next.set("sort", e.target.value);
    next.delete("cursor"); // re-sort from the first page
    router.push(store.href(`/search?${next.toString()}`));
  }

  return (
    <label className="flex items-center gap-2 text-sm text-gray-600">
      <span className="hidden sm:inline">Rūšiuoti:</span>
      <select
        value={current}
        onChange={change}
        className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 outline-none focus:border-brand-400"
      >
        {OPTIONS.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

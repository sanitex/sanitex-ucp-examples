"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, useEffect } from "react";
import { useStore } from "./StoreProvider";

export function SearchBar({ placeholder }: { placeholder?: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const store = useStore();
  const [value, setValue] = useState("");

  // Keep the box in sync with the URL when on /search.
  useEffect(() => {
    setValue(params.get("q") ?? "");
  }, [params]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const q = value.trim();
    router.push(store.href(q ? `/search?q=${encodeURIComponent(q)}` : "/search"));
  }

  return (
    <form onSubmit={submit} className="relative">
      <input
        type="search"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder={placeholder ?? store.searchPlaceholder}
        aria-label="Paieška"
        className="w-full rounded-full border border-brand-200 bg-brand-50/40 pl-4 pr-12 py-2.5 text-sm outline-none focus:border-brand-400 focus:bg-white focus:ring-2 focus:ring-brand-200"
      />
      <button
        type="submit"
        aria-label="Ieškoti"
        className="absolute right-1 top-1/2 -translate-y-1/2 rounded-full bg-brand-600 px-3 py-1.5 text-white hover:bg-brand-700"
      >
        🔍
      </button>
    </form>
  );
}

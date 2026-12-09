"use client";

import Link from "next/link";
import { useState, useTransition } from "react";
import { setWishlistedAction } from "@/lib/actions";

/**
 * The storefront heart. Not optimistic: it flips only after the merchant confirmed the write, like the
 * add-to-cart button. A guest gets a sign-in link instead — the wishlist belongs to the buyer's account.
 */
export function WishlistButton({
  productId,
  initiallySaved,
  loginHref,
}: {
  productId: string;
  initiallySaved: boolean;
  /** Set for a guest: the heart links to sign-in. */
  loginHref?: string;
}) {
  const [saved, setSaved] = useState(initiallySaved);
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const label = saved ? "Išsaugota norų sąraše" : "Išsaugoti norų sąraše";
  const heart = <span aria-hidden className={saved ? "text-rose-600" : "text-gray-400"}>{saved ? "♥" : "♡"}</span>;

  if (loginHref) {
    return (
      <Link href={loginHref} className="inline-flex items-center gap-2 text-sm text-gray-600 hover:text-gray-900">
        {heart} Prisijunkite, kad išsaugotumėte
      </Link>
    );
  }

  function toggle() {
    setError(null);
    startTransition(async () => {
      const res = await setWishlistedAction(productId, !saved);
      if (res.ok) setSaved(!saved);
      else setError(res.message ?? "Nepavyko");
    });
  }

  return (
    <div className="flex flex-col gap-1">
      <button
        type="button"
        onClick={toggle}
        disabled={pending}
        aria-pressed={saved}
        className="inline-flex items-center gap-2 text-sm text-gray-700 hover:text-gray-900 disabled:opacity-60"
      >
        {heart} {pending ? "Saugoma…" : label}
      </button>
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  );
}

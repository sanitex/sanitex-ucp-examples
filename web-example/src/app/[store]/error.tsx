"use client";

import Link from "next/link";
import { useStore } from "@/components/StoreProvider";

export default function Error({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const store = useStore();
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <p className="text-5xl" aria-hidden>⚠️</p>
      <h1 className="mt-4 text-xl font-semibold text-gray-800">Įvyko klaida</h1>
      <p className="mt-2 text-sm text-gray-500">
        Nepavyko įkelti duomenų iš {store.brand}. Bandykite dar kartą.
      </p>
      <div className="mt-6 flex gap-3">
        <button
          onClick={reset}
          className="rounded-lg bg-brand-600 px-5 py-2.5 font-medium text-white hover:bg-brand-700"
        >
          Bandyti dar kartą
        </button>
        <Link
          href={store.href("/")}
          className="rounded-lg border border-gray-300 px-5 py-2.5 font-medium text-gray-700 hover:bg-gray-50"
        >
          Į pradžią
        </Link>
      </div>
    </div>
  );
}

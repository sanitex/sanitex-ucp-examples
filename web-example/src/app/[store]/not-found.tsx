"use client";

import Link from "next/link";
import { useStore } from "@/components/StoreProvider";

export default function NotFound() {
  const store = useStore();
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center px-4 text-center">
      <p className="text-5xl" aria-hidden>🔎</p>
      <h1 className="mt-4 text-xl font-semibold text-gray-800">Puslapis nerastas</h1>
      <p className="mt-2 text-gray-500">Prekė arba puslapis neegzistuoja.</p>
      <Link
        href={store.href("/")}
        className="mt-6 rounded-lg bg-brand-600 px-5 py-3 font-medium text-white hover:bg-brand-700"
      >
        Į pradžią
      </Link>
    </div>
  );
}

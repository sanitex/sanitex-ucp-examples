"use client";

import { useState, useTransition } from "react";
import { saveBuyerAction } from "@/lib/actions";
import type { Buyer } from "@/lib/ucp/types";

export function BuyerForm({
  checkoutId,
  initial,
}: {
  checkoutId: string;
  initial?: Buyer;
}) {
  const [pending, startTransition] = useTransition();
  const [saved, setSaved] = useState(false);
  const [buyer, setBuyer] = useState<Buyer>({
    first_name: initial?.first_name ?? "",
    last_name: initial?.last_name ?? "",
    email: initial?.email ?? "",
    phone_number: initial?.phone_number ?? "",
  });

  function update(field: keyof Buyer, value: string) {
    setBuyer((b) => ({ ...b, [field]: value }));
    setSaved(false);
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    startTransition(async () => {
      await saveBuyerAction(checkoutId, buyer);
      setSaved(true);
    });
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Vardas" value={buyer.first_name ?? ""} onChange={(v) => update("first_name", v)} />
        <Field label="Pavardė" value={buyer.last_name ?? ""} onChange={(v) => update("last_name", v)} />
      </div>
      <Field label="El. paštas" type="email" value={buyer.email ?? ""} onChange={(v) => update("email", v)} />
      <Field label="Telefonas" type="tel" value={buyer.phone_number ?? ""} onChange={(v) => update("phone_number", v)} placeholder="+3706…" />
      <button
        type="submit"
        disabled={pending}
        className="rounded-lg border border-brand-300 bg-white px-4 py-2 text-sm font-medium text-brand-700 hover:bg-brand-50 disabled:opacity-50"
      >
        {pending ? "Išsaugoma…" : saved ? "Išsaugota ✓" : "Išsaugoti kontaktus"}
      </button>
    </form>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  placeholder?: string;
}) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-gray-600">{label}</span>
      <input
        type={type}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg border border-gray-300 px-3 py-2 outline-none focus:border-brand-400 focus:ring-2 focus:ring-brand-200"
      />
    </label>
  );
}

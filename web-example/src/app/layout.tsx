import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin", "latin-ext"], variable: "--font-inter" });

export const metadata: Metadata = {
  title: "UCP Example Store",
  description:
    "Pavyzdinė pirkėjo platforma, demonstruojanti darbą su ePromo ir Officeday UCP (Universal Commerce Protocol).",
};

// The root layout is store-agnostic: the landing page picks a store, and
// src/app/[store]/layout.tsx adds the storefront chrome (header, cart, theme).
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="lt" className={inter.variable}>
      <body className="min-h-screen flex flex-col font-sans antialiased">{children}</body>
    </html>
  );
}

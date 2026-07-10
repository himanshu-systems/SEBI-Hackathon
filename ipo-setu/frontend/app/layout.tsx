import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "IPO Setu — SME Offer Document Studio",
  description: "Generate a disclosure-ready SME IPO draft offer document, with citation-backed checks.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

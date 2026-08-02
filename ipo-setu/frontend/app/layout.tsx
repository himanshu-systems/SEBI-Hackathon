import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Source_Serif_4 } from "next/font/google";
import "./globals.css";

/* Self-hosted at build time by next/font — no CDN request at runtime, so the app works
   offline and introduces no third-party origin. `swap` keeps first paint immediate. */
const sans = Inter({ subsets: ["latin"], display: "swap", variable: "--font-sans" });
const mono = JetBrains_Mono({
  subsets: ["latin"], display: "swap", variable: "--font-mono",
  weight: ["400", "500", "600"],
});
/* Only ever used inside the document preview: a DRHP is a printed legal instrument and its
   preview should not read as UI chrome. */
const serif = Source_Serif_4({ subsets: ["latin"], display: "swap", variable: "--font-serif" });

export const metadata: Metadata = {
  title: "IPO Setu — SME Offer Document Studio",
  description:
    "Generate a disclosure-ready SME IPO draft offer document, with citation-backed checks.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning
          className={`${sans.variable} ${mono.variable} ${serif.variable}`}>
      <head>
        {/* Resolve the theme before first paint, so a dark-mode user never sees a white flash.
            Inline and synchronous by necessity; it is three lines and touches only the root. */}
        <script dangerouslySetInnerHTML={{ __html:
`(function(){try{var t=localStorage.getItem('ipo-theme');
if(!t)t=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';
document.documentElement.dataset.theme=t;}catch(e){document.documentElement.dataset.theme='dark';}})();`
        }} />
      </head>
      <body>{children}</body>
    </html>
  );
}

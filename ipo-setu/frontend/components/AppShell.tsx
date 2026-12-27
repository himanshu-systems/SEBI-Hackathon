"use client";
/* ============================================================================
   The chrome shared by every signed-in surface.  Spec: docs/DESIGN-SYSTEM.md §5
   ----------------------------------------------------------------------------
   The dashboard and the studio are the same product, so they get the same
   frame: one sidebar, one topbar, one place the theme toggle lives. Only the
   body differs.
   ========================================================================== */
import React, { useEffect, useRef } from "react";
import Link from "next/link";
import { ThemeToggle } from "./ThemeToggle";
import "./shell.css";

/** Drawn here, not taken from a font: signs like ◱ are missing on some phones. */
const ICONS = {
  overview: "M3 3h6v6H3zM11 3h6v6h-6zM3 11h6v6H3zM11 11h6v6h-6z",
  findings: "M3 5l1.5 1.5L7 4M3 10.5L4.5 12 7 9.5M3 16l1.5 1.5L7 15M10 5.5h7M10 11h7M10 16.5h7",
  documents: "M2.5 5a1 1 0 0 1 1-1h4l2 2h7a1 1 0 0 1 1 1v8.5a1 1 0 0 1-1 1h-13a1 1 0 0 1-1-1z",
  images: "M3 4h14v12H3zM3 13.5l4-4 3.5 3.5 2.5-2.5 4 4M12.5 7.2h.01",
  preview: "M5 2.5h7l3.5 3.5v11.5H5zM12 2.5V6h3.5M7.5 9.5h5.5M7.5 12h5.5M7.5 14.5h3.5",
  ask: "M3 4h14v10h-7l-4 3.5V14H3zM8 7.8a2 2 0 1 1 2.8 1.8c-.6.3-.8.6-.8 1.1M10 12.3h.01",
  law: "M10 3v14M6.5 17h7M4 5.5l6-1 6 1M4 5.5L2 11h4zM16 5.5L14 11h4zM2 11a2 2 0 0 0 4 0M14 11a2 2 0 0 0 4 0",
  studio: "M4 16l.8-3.4L13.5 4l2.6 2.6-8.7 8.6zM11.7 5.8l2.6 2.6M10.5 16.5H17",
} as const;

export const SHELL_NAV = [
  { href: "/dashboard", icon: "overview", label: "Overview" },
  { href: "/findings", icon: "findings", label: "Findings" },
  { href: "/documents", icon: "documents", label: "Documents" },
  { href: "/assets", icon: "images", label: "Images" },
  { href: "/preview", icon: "preview", label: "Preview" },
  { href: "/ask", icon: "ask", label: "Ask" },
  { href: "/law", icon: "law", label: "The law" },
  { href: "/studio", icon: "studio", label: "The studio" },
] as const;

export function AppShell({
  current, crumb, badge, topbarExtra, children, mainId = "shell-main", openTasks,
}: {
  /** href of the nav entry to mark aria-current */
  current: string;
  crumb: React.ReactNode;
  badge?: React.ReactNode;
  topbarExtra?: React.ReactNode;
  children: React.ReactNode;
  mainId?: string;
  /** shown against Overview — the count of tasks still to do */
  openTasks?: number;
}) {
  const nav = useRef<HTMLElement>(null);
  // On a phone the entries stand in one row that is wider than the screen. The page one is on must be seen in it.
  useEffect(() => {
    const row = nav.current, here = row?.querySelector<HTMLElement>('[aria-current="page"]');
    if (row && here) row.scrollLeft = here.offsetLeft - (row.clientWidth - here.clientWidth) / 2;
  }, [current]);
  return (
    <div className="sh">
      <aside className="sh-side">
        <Link href="/" className="sh-brand">
          <span className="sh-mark" aria-hidden>इ</span><span>IPO Setu</span>
        </Link>
        <div className="sh-navlabel">Workspace</div>
        <nav className="sh-nav" aria-label="Sections" ref={nav}>
          {SHELL_NAV.map((n) => (
            <Link key={n.href} href={n.href}
                  aria-current={n.href === current ? "page" : undefined}>
              <svg className="sh-navicon" viewBox="0 0 20 20" aria-hidden><path d={ICONS[n.icon]} /></svg>
              <span>{n.label}</span>
              {n.href === "/dashboard" && openTasks !== undefined && (
                <span className="sh-navcount">{openTasks}</span>
              )}
            </Link>
          ))}
        </nav>
        <div className="sh-sidefoot"><ThemeToggle /></div>
      </aside>

      <div className="sh-main">
        <a className="skiplink" href={`#${mainId}`}>Skip to content</a>
        <header className="sh-top">
          <span className="sh-crumb">{crumb}</span>
          <div className="sh-topright">{topbarExtra}{badge}</div>
        </header>
        <main className="sh-body" id={mainId}>{children}</main>
      </div>
    </div>
  );
}

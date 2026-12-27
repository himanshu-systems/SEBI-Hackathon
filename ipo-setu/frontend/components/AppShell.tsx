"use client";
/* ============================================================================
   The chrome shared by every signed-in surface.  Spec: docs/DESIGN-SYSTEM.md §5
   ----------------------------------------------------------------------------
   The dashboard and the studio are the same product, so they get the same
   frame: one sidebar, one topbar, one place the theme toggle lives. Only the
   body differs.
   ========================================================================== */
import React from "react";
import Link from "next/link";
import { ThemeToggle } from "./ThemeToggle";
import "./shell.css";

export const SHELL_NAV = [
  { href: "/dashboard", icon: "◧", label: "Overview" },
  { href: "/findings", icon: "≡", label: "Findings" },
  { href: "/documents", icon: "◫", label: "Documents" },
  { href: "/assets", icon: "◱", label: "Images" },
  { href: "/preview", icon: "▧", label: "Preview" },
  { href: "/law", icon: "§", label: "The law" },
  { href: "/studio", icon: "▤", label: "The studio" },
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
  return (
    <div className="sh">
      <aside className="sh-side">
        <Link href="/" className="sh-brand">
          <span className="sh-mark" aria-hidden>इ</span><span>IPO Setu</span>
        </Link>
        <div className="sh-navlabel">Workspace</div>
        <nav className="sh-nav" aria-label="Sections">
          {SHELL_NAV.map((n) => (
            <Link key={n.href} href={n.href}
                  aria-current={n.href === current ? "page" : undefined}>
              <span className="sh-navicon" aria-hidden>{n.icon}</span>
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

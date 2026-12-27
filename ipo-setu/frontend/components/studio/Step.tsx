"use client";
// The frame every step of the studio stands in.
import React from "react";
import Link from "next/link";
import { changeDraft } from "@/lib/draft";
import type { AiStatus } from "@/lib/api";
import type { Elsewhere } from "@/lib/model";
import { Button, Notice } from "../ui";

export const STEPS = ["Issuer", "Worklist", "Financials", "Documents", "Diligence", "AI Draft", "Generate", "Review"] as const;

export interface StepProps {
  issuer: any;
  ai: AiStatus | null;
  go: (step: number) => void;
}

export function Step({ at, title, sub, action, children, onNext }: {
  at: number; title: string; sub: React.ReactNode; action?: React.ReactNode; children: React.ReactNode;
  /** Goes on to the next step. Without it the step has its own last word. */
  onNext?: () => void;
}) {
  return (
    <section className="card st" aria-labelledby={`step-${at}`}>
      <header className="st-head">
        <div><h2 id={`step-${at}`}>{at + 1} · {title}</h2><p className="sub">{sub}</p></div>
        {action && <div className="st-act">{action}</div>}
      </header>
      {children}
      {onNext && <div className="btnrow st-next"><span className="spacer" /><Button variant="primary" onClick={onNext}>Continue to {STEPS[at + 1]}</Button></div>}
    </section>
  );
}

/** The server did not answer. What was shown before stays; this says that it may be old. */
export function Trouble({ problem, retry, what }: { problem: string; retry: () => void; what: string }) {
  if (!problem) return null;
  return <Notice tone="red" word={what} action={<Button size="sm" onClick={retry}>Try again</Button>}>{problem}</Notice>;
}

const PLACES: Record<Elsewhere, { say: string; step?: number; href?: string; go: string }> = {
  papers: { say: "This is about a paper: its status, date or UDIN.", step: 3, go: "Open the papers" },
  years: { say: "This is answered in the figures of your accounts, year by year.", step: 2, go: "Open the years" },
  files: { say: "This comes from your restated statements. Upload them and take them over.", href: "/documents", go: "Open your files" },
  text: { say: "This is about a text of the document.", step: 5, go: "Open the texts" },
  pictures: { say: "This is about a picture.", href: "/assets", go: "Open the images" },
};
/** The way to what has a screen of its own. */
export function OnAnotherScreen({ at }: { at: Elsewhere }) {
  const p = PLACES[at];
  return (
    <p className="st-elsewhere">{p.say}{" "}
      <Link href={p.href ?? "/studio"} onClick={() => { if (p.step !== undefined) changeDraft({ step: p.step }); }}>{p.go}</Link>
    </p>
  );
}

/** Something that opens below its own heading. What is inside is made only when it is open. */
export function Fold({ open, onFlip, head, side, children, className }: {
  open: boolean; onFlip: () => void; head: React.ReactNode; side?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  const id = React.useId();
  return (
    <div className={`fold${open ? " is-open" : ""}${className ? ` ${className}` : ""}`}>
      <button type="button" className="fold-head" aria-expanded={open} aria-controls={open ? id : undefined} onClick={onFlip}>
        <span className="fe-arrow" aria-hidden>▸</span><span className="fold-name">{head}</span>{side && <span className="fold-side">{side}</span>}
      </button>
      {open && <div className="fold-body" id={id}>{children}</div>}
    </div>
  );
}

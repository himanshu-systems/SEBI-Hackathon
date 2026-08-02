"use client";
/* ============================================================================
   Loading states.  Spec: docs/DESIGN-SYSTEM.md §12
   ----------------------------------------------------------------------------
   Two rules:

   1. A skeleton must match the shape of what replaces it. A generic grey bar
      that becomes a four-column table reflows the page and reads as a glitch.
   2. Anything that can take more than about a second says what it is doing, in
      words. "Loading…" tells the user nothing they had not already guessed;
      "Running 57 checks" tells them why it is taking a moment.

   Nothing here fakes progress. A determinate bar that is not measuring anything
   is a lie about how far along the work is, so long operations get a described
   stage instead.
   ========================================================================== */
import React, { useEffect, useState } from "react";

/** Skeleton shaped like the four stat tiles. */
export function TilesSkeleton({ n = 4 }: { n?: number }) {
  return (
    <div className="sh-tiles" aria-hidden>
      {Array.from({ length: n }, (_, i) => (
        <div className="ui-stat t-neutral" key={i}>
          <span className="ui-skel" style={{ width: "55%", height: 11 }} />
          <span className="ui-skel" style={{ width: "35%", height: 26, marginTop: 8 }} />
          <span className="ui-skel" style={{ width: "70%", height: 10, marginTop: 6 }} />
        </div>
      ))}
    </div>
  );
}

/** Skeleton shaped like a severity/owner row list. */
export function RowsSkeleton({ n = 6, sev = true }: { n?: number; sev?: boolean }) {
  return (
    <div aria-hidden>
      {Array.from({ length: n }, (_, i) => (
        <div key={i} style={{
          display: "grid", gridTemplateColumns: sev ? "76px minmax(0,1fr) 54px" : "minmax(0,1fr) 54px",
          gap: "var(--s-3)", alignItems: "center",
          padding: "var(--s-3) 0", borderTop: i ? "1px solid var(--line)" : undefined,
        }}>
          {sev && <span className="ui-skel" style={{ width: "100%", height: 10 }} />}
          <div>
            <span className="ui-skel" style={{ width: `${88 - (i % 4) * 11}%`, height: 12 }} />
            <span className="ui-skel" style={{ width: `${58 - (i % 3) * 9}%`, height: 9, marginTop: 6 }} />
          </div>
          <span className="ui-skel" style={{ width: "100%", height: 10 }} />
        </div>
      ))}
    </div>
  );
}

/** Skeleton shaped like the document sheet: headings, paragraphs, a table. */
export function SheetSkeleton() {
  return (
    <div className="pv-sheet" aria-hidden>
      <span className="ui-skel" style={{ width: "58%", height: 16, margin: "0 auto 18px" }} />
      {[96, 88, 92, 74].map((w, i) => (
        <span key={i} className="ui-skel" style={{ width: `${w}%`, height: 10, marginBottom: 9 }} />
      ))}
      <span className="ui-skel" style={{ width: "100%", height: 92, margin: "20px 0" }} />
      {[94, 86, 90].map((w, i) => (
        <span key={i} className="ui-skel" style={{ width: `${w}%`, height: 10, marginBottom: 9 }} />
      ))}
    </div>
  );
}

/**
 * A described wait. `stages` are shown in order as elapsed time passes their
 * threshold, so the message tracks what is plausibly happening rather than
 * pretending to know a percentage.
 */
export function Working({ stages, className }: {
  stages: { after: number; text: string }[];
  className?: string;
}) {
  const [ms, setMs] = useState(0);
  useEffect(() => {
    const t0 = Date.now();
    const id = setInterval(() => setMs(Date.now() - t0), 250);
    return () => clearInterval(id);
  }, []);

  const current = [...stages].reverse().find((s) => ms >= s.after) ?? stages[0];
  const slow = ms > 6000;

  return (
    <div className={"working " + (className ?? "")} role="status" aria-live="polite">
      <span className="working-spin" aria-hidden />
      <span className="working-text">{current?.text}</span>
      {slow && (
        <span className="working-slow">
          Still going — a full pass over a large issuer can take a few seconds.
        </span>
      )}
    </div>
  );
}

/** The stage scripts, kept together so the wording stays consistent. */
export const STAGES = {
  validate: [
    { after: 0, text: "Running 57 checks against your record…" },
    { after: 1200, text: "Matching each finding to the regulation it comes from…" },
  ],
  dashboard: [
    { after: 0, text: "Reading your company record…" },
    { after: 900, text: "Running the checks, the worklist and the evidence register…" },
    { after: 2500, text: "Grouping what is left by who has to answer it…" },
  ],
  preview: [
    { after: 0, text: "Building the document…" },
    { after: 1500, text: "Laying out 36 chapters…" },
    { after: 4000, text: "Counting the gaps in each chapter…" },
  ],
  generate: [
    { after: 0, text: "Assembling the document…" },
    { after: 2000, text: "Writing 36 chapters and their tables…" },
    { after: 6000, text: "Finishing the file — this one is large…" },
  ],
  narrative: [
    { after: 0, text: "Drafting the narrative…" },
    { after: 2000, text: "Substituting every figure from your data…" },
    { after: 5000, text: "Auditing the draft for figures that do not trace to a field…" },
  ],
  extract: [
    { after: 0, text: "Reading the document…" },
    { after: 1500, text: "Pulling out the figures…" },
  ],
} as const;

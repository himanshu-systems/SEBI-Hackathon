"use client";
/* ============================================================================
   Orientation for someone who has never filed an IPO.
   ----------------------------------------------------------------------------
   The product knows a great deal about SEBI ICDR and assumes the reader does
   too. A first-time founder does not know what a DRHP is, what a BRLM does, or
   why the system is asking for a tripartite agreement.

   Two components, both dismissible and both remembered:

     <FirstRun>   a one-time panel at the top of a surface saying, in plain
                  words, what this screen is for and what to do next.
     <Term>       an inline gloss on a piece of jargon the first time it appears.

   Neither hides anything. Density stays; this only adds a way in.
   ========================================================================== */
import React, { useEffect, useState } from "react";

const KEY = (id: string) => `ipo-seen-${id}`;

export function FirstRun({
  id, title, children, next,
}: {
  /** stable id — dismissal is remembered against it */
  id: string;
  title: string;
  children: React.ReactNode;
  /** the single next action, stated as an instruction */
  next?: string;
}) {
  // `null` until we have read localStorage, so the panel never flashes for
  // someone who dismissed it long ago.
  const [show, setShow] = useState<boolean | null>(null);

  useEffect(() => {
    try { setShow(localStorage.getItem(KEY(id)) !== "1"); }
    catch { setShow(true); }
  }, [id]);

  const dismiss = () => {
    try { localStorage.setItem(KEY(id), "1"); } catch {}
    setShow(false);
  };

  if (!show) return null;

  return (
    <aside className="fr" aria-label="What this screen is for">
      <div className="fr-body">
        <p className="fr-eyebrow">New here?</p>
        <h2 className="fr-title">{title}</h2>
        <div className="fr-text">{children}</div>
        {next && <p className="fr-next"><b>Do this next:</b> {next}</p>}
      </div>
      <button type="button" className="fr-close" onClick={dismiss}
              aria-label="Dismiss this explanation">
        Got it
      </button>
    </aside>
  );
}

/** An inline gloss. Keyboard reachable, not hover-only. */
export function Term({ word, children }: { word: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <span className="term-wrap">
      <button type="button" className="term" aria-expanded={open}
              onClick={() => setOpen((o) => !o)}>
        {word}
      </button>
      {open && (
        <span className="term-pop" role="note">
          {children}
        </span>
      )}
    </span>
  );
}

/** Reset every dismissal — offered in the studio so the tour can be replayed. */
export function ReplayExplainers({ ids }: { ids: string[] }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" className="fr-replay" onClick={() => {
      try { ids.forEach((i) => localStorage.removeItem(KEY(i))); } catch {}
      setDone(true);
      location.reload();
    }}>
      {done ? "Restoring…" : "Show the explanations again"}
    </button>
  );
}

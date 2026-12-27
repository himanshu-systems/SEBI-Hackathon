"use client";
/* ============================================================================
   Primitives.  Specification: docs/DESIGN-SYSTEM.md
   ----------------------------------------------------------------------------
   Every interactive element defines rest / hover / active / focus-visible /
   disabled. Styling lives in globals.css under `/* --- ui primitives --- *\/`
   so the whole system stays inspectable in one file rather than scattered
   across component-local styles.
   ========================================================================== */
import React, { useEffect, useId, useRef, useState } from "react";

const cx = (...v: (string | false | null | undefined)[]) => v.filter(Boolean).join(" ");

/* -------------------------------------------------------------------- button */
export type BtnVariant = "primary" | "secondary" | "ghost" | "danger";
export type Size = "sm" | "md" | "lg";

export const Button = React.forwardRef<HTMLButtonElement, React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant; size?: Size; loading?: boolean; icon?: React.ReactNode;
}>(function Button({ variant = "secondary", size = "md", loading, icon, className, children, ...rest }, ref) {
  return (
    <button type="button" {...rest} ref={ref} className={cx("btn", `btn-${variant}`, `btn-${size}`, className)}
            disabled={rest.disabled || loading} aria-busy={loading || undefined}>
      {loading ? <span className="btn-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

/** A button for what cannot be taken back. It says what will happen before it does it. */
export function Confirm({ label, question, sure, onConfirm, variant = "ghost", size = "md", loading }: {
  label: string; question: string; sure: string; onConfirm: () => void; variant?: BtnVariant; size?: Size; loading?: boolean;
}) {
  const [asking, setAsking] = useState(false);
  const opener = useRef<HTMLButtonElement>(null), keep = useRef<HTMLButtonElement>(null);
  const was = useRef(false);
  useEffect(() => {
    if (asking) keep.current?.focus();
    else if (was.current) opener.current?.focus();
    was.current = asking;
  }, [asking]);
  if (!asking) return <Button ref={opener} variant={variant} size={size} loading={loading} onClick={() => setAsking(true)}>{label}</Button>;
  return (
    <span className="ui-confirm" role="group" aria-label={question} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setAsking(false); } }}>
      <span className="ui-confirmq">{question}</span>
      <Button variant="danger" size={size} onClick={() => { setAsking(false); onConfirm(); }}>{sure}</Button>
      <Button ref={keep} size={size} onClick={() => setAsking(false)}>Cancel</Button>
    </span>
  );
}

/** Something the reader should know before going on. The word in front says how serious it is. */
export function Notice({ tone = "accent", word, children, action }: { tone?: Tone; word?: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className={cx("ui-notice", `t-${tone}`)} role={tone === "red" ? "alert" : "status"}>
      <div>{word && <b className="ui-noticeword">{word}: </b>}{children}</div>
      {action && <div className="ui-noticeact">{action}</div>}
    </div>
  );
}

/* --------------------------------------------------------------------- field */
export function Field({
  label, hint, error, required, htmlFor, children,
}: {
  label: string; hint?: string; error?: string; required?: boolean;
  htmlFor?: string; children: React.ReactNode;
}) {
  // aria-describedby is wired by the caller passing the same id; the hint and error
  // carry deterministic ids derived from it.
  return (
    <div className={cx("uf", error && "uf-err")}>
      <label className="uf-label" htmlFor={htmlFor}>
        {label}
        {required && <span className="uf-req" aria-hidden> *</span>}
      </label>
      {children}
      {hint && !error && <p className="uf-hint" id={htmlFor && `${htmlFor}-hint`}>{hint}</p>}
      {error && (
        <p className="uf-error" id={htmlFor && `${htmlFor}-error`} role="alert">
          <span aria-hidden>⚠ </span>{error}
        </p>
      )}
    </div>
  );
}

export const Input = React.forwardRef<HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }>(
  function Input({ invalid, className, ...rest }, ref) {
    return <input ref={ref} {...rest} aria-invalid={invalid || undefined}
                  className={cx("ui-input", invalid && "is-invalid", className)} />;
  });

export function Select({ invalid, className, children, ...rest }:
  React.SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }) {
  return (
    <div className="ui-selwrap">
      <select {...rest} aria-invalid={invalid || undefined}
              className={cx("ui-input", "ui-select", invalid && "is-invalid", className)}>
        {children}
      </select>
      <span className="ui-selarrow" aria-hidden>▾</span>
    </div>
  );
}

/* ------------------------------------------------------------- grouped select */
/* A native <select>'s CLOSED box can be styled (see .ui-select above) but its
   OPEN dropdown is drawn by the OS, not the browser page — no CSS reaches it.
   For a single-level list that's a reasonable trade against a native control's
   free keyboard/screen-reader support. Once options are grouped (this app's
   document-kind picker groups by data category), the OS popup starts showing
   raw internal group keys with no styling hook to fix them, which is what
   this replaces: full visual control, built to the same aria-listbox pattern
   a native select gives you for free, so nothing is lost accessibility-wise. */
export interface GroupedSelectOption { value: string; label: string; }
export interface GroupedSelectGroup { label: string; options: GroupedSelectOption[]; }

export function GroupedSelect({ value, onChange, groups, ariaLabel, id, placeholder }: {
  value: string; onChange: (v: string) => void; groups: GroupedSelectGroup[];
  ariaLabel: string; id?: string; placeholder?: string;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const typed = useRef({ letters: "", at: 0 });
  const own = useId();
  const flat = groups.flatMap((g) => g.options);
  const selected = flat.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return;
    const onDocDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    setActive(Math.max(0, flat.findIndex((o) => o.value === value)));
    listRef.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!open) return;
    listRef.current?.querySelector<HTMLElement>(`[data-idx="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const shut = () => { setOpen(false); buttonRef.current?.focus(); };        // the keyboard stays where it was
  const commit = (v: string) => { shut(); onChange(v); };
  const jump = (letter: string, now: number) => {                            // typing the beginning of a name goes to it
    const t = typed.current;
    t.letters = now - t.at < 700 ? t.letters + letter : letter;
    t.at = now;
    const found = flat.findIndex((o) => o.label.toLowerCase().startsWith(t.letters.toLowerCase()));
    if (found >= 0) setActive(found);
  };

  let cursor = -1;
  return (
    <div className="ui-gsel" ref={rootRef}>
      <button type="button" id={id} ref={buttonRef} className="ui-input ui-select ui-gsel-trigger"
              aria-haspopup="listbox" aria-expanded={open} aria-label={`${ariaLabel}: ${selected?.label ?? placeholder ?? "nothing chosen"}`}
              onClick={() => setOpen((o) => !o)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
                  e.preventDefault(); setOpen(true);
                }
              }}>
        <span className="ui-gsel-value">{selected?.label ?? placeholder ?? "Select…"}</span>
      </button>
      <span className="ui-selarrow" aria-hidden>▾</span>
      {open && (
        <ul className="ui-gsel-list" role="listbox" aria-label={ariaLabel}
            tabIndex={-1} ref={listRef} aria-activedescendant={flat[active] ? `${own}-${active}` : undefined}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(flat.length - 1, i + 1)); }
              else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(0, i - 1)); }
              else if (e.key === " " && e.timeStamp - typed.current.at < 700) { e.preventDefault(); jump(" ", e.timeStamp); }
              else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (flat[active]) commit(flat[active].value); }
              else if (e.key === "Home") { e.preventDefault(); setActive(0); }
              else if (e.key === "End") { e.preventDefault(); setActive(flat.length - 1); }
              else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); shut(); }
              else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) jump(e.key, e.timeStamp);
              else if (e.key === "Tab") { setOpen(false); }
            }}>
          {groups.map((g) => (
            <React.Fragment key={g.label}>
              <li role="presentation" className="ui-gsel-grouplabel">{g.label}</li>
              {g.options.map((o) => {
                cursor++;
                const idx = cursor;
                return (
                  <li key={o.value} id={`${own}-${idx}`} role="option" aria-selected={o.value === value} data-idx={idx}
                      className={cx("ui-gsel-opt", idx === active && "is-active", o.value === value && "is-selected")}
                      onMouseEnter={() => setActive(idx)} onClick={() => commit(o.value)}>
                    {o.label}
                  </li>
                );
              })}
            </React.Fragment>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------------- card */
export function Card({ title, subtitle, action, pad = true, className, children }: {
  title?: React.ReactNode; subtitle?: React.ReactNode; action?: React.ReactNode;
  pad?: boolean; className?: string; children?: React.ReactNode;
}) {
  return (
    <section className={cx("ui-card", className)}>
      {(title || action) && (
        <header className="ui-cardhead">
          <div>
            {title && <h2 className="ui-cardtitle">{title}</h2>}
            {subtitle && <p className="ui-cardsub">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={pad ? "ui-cardbody" : undefined}>{children}</div>
    </section>
  );
}

/* --------------------------------------------------------------------- badge */
export type Tone = "neutral" | "accent" | "green" | "amber" | "red" | "needs";

export function Badge({ tone = "neutral", dot, children }: {
  tone?: Tone; dot?: boolean; children: React.ReactNode;
}) {
  // R3: the word is always present. `dot` adds colour, never replaces the label.
  return (
    <span className={cx("ui-badge", `t-${tone}`)}>
      {dot && <span className="ui-dot" aria-hidden />}{children}
    </span>
  );
}

/* ---------------------------------------------------------------- stat tile */
export function Stat({ label, value, hint, tone = "neutral" }: {
  label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: Tone;
}) {
  return (
    <div className={cx("ui-stat", `t-${tone}`)}>
      <div className="ui-statlabel">{label}</div>
      <div className="ui-statvalue">{value}</div>
      {hint && <div className="ui-stathint">{hint}</div>}
    </div>
  );
}

/* ----------------------------------------------------- product-specific ---- */

/** A regulation reference under a claim. Never truncated — a half-shown citation
 *  is worse than none, so it wraps instead. */
export function Citation({ children }: { children: React.ReactNode }) {
  return <p className="ui-cite"><span aria-hidden>§ </span>{children}</p>;
}

/** The filing convention adopted as a UI token. Distinct from empty and from zero;
 *  names the field that would fill it. */
export function Blank({ field }: { field?: string }) {
  return (
    <span className="ui-blank" title={field ? `Awaiting: ${field}` : "Not yet supplied"}
          role="img" aria-label={field ? `Not yet supplied — ${field}` : "Not yet supplied"}>
      [●]
    </span>
  );
}

/** R1 made visible: a figure you can interrogate. Sourced and unsourced must never
 *  look the same, and the difference is never colour alone. */
export function Provenance({ sourced, source, children }: {
  sourced: boolean; source?: string; children: React.ReactNode;
}) {
  return (
    <span className={cx("ui-prov", sourced ? "is-sourced" : "is-unsourced")}
          title={sourced ? `Source: ${source}` : "No source — verify before filing"}>
      {children}
      <span className="ui-provmark" aria-hidden>{sourced ? "✓" : "?"}</span>
      <span className="sr-only">{sourced ? ` (sourced from ${source})` : " (unsourced)"}</span>
    </span>
  );
}

/* ---------------------------------------------------------------- feedback */
export function Empty({ icon, title, body, action }: {
  icon?: React.ReactNode; title: string; body?: string; action?: React.ReactNode;
}) {
  return (
    <div className="ui-empty">
      {icon && <div className="ui-emptyicon" aria-hidden>{icon}</div>}
      <p className="ui-emptytitle">{title}</p>
      {body && <p className="ui-emptybody">{body}</p>}
      {action}
    </div>
  );
}

export function Skeleton({ w, h = 14, r }: { w?: number | string; h?: number; r?: number }) {
  return <span className="ui-skel" aria-hidden
                style={{ width: w ?? "100%", height: h, borderRadius: r ?? 4 }} />;
}

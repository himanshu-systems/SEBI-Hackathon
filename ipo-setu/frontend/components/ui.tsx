"use client";
/* ============================================================================
   Primitives.  Specification: docs/DESIGN-SYSTEM.md
   ----------------------------------------------------------------------------
   Every interactive element defines rest / hover / active / focus-visible /
   disabled. Styling lives in globals.css under `/* --- ui primitives --- *\/`
   so the whole system stays inspectable in one file rather than scattered
   across component-local styles.
   ========================================================================== */
import React from "react";

const cx = (...v: (string | false | null | undefined)[]) => v.filter(Boolean).join(" ");

/* -------------------------------------------------------------------- button */
type BtnVariant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

export function Button({
  variant = "secondary", size = "md", loading, icon, className, children, ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: BtnVariant; size?: Size; loading?: boolean; icon?: React.ReactNode;
}) {
  return (
    <button {...rest} className={cx("btn", `btn-${variant}`, `btn-${size}`, className)}
            disabled={rest.disabled || loading} aria-busy={loading || undefined}>
      {loading ? <span className="btn-spin" aria-hidden /> : icon}
      {children}
    </button>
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

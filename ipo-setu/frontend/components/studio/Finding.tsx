"use client";
/* One result of the checks, the same wherever it is shown: how serious it is in a word, what was found, the rule it
   rests on, and the fields that answer it. */
import React from "react";
import Link from "next/link";
import type { Finding, Severity } from "@/lib/api";
import { lawLink } from "@/lib/law";
import { Badge, Tone } from "../ui";
import { AnswerHere } from "./Answers";

export const SEVERITY: Record<Severity, { word: string; many: string; tone: Tone; means: string }> = {
  RED: { word: "Blocking", many: "Blocking", tone: "red", means: "You cannot file until this is put right." },
  NEEDS_INPUT: { word: "Needs an answer", many: "Need an answer", tone: "needs", means: "A question, not a mistake. Somebody has to answer it." },
  AMBER: { word: "Confirm", many: "To confirm", tone: "amber", means: "Nothing wrong so far, but somebody has to look at it before you file." },
  GREEN: { word: "Passed", many: "Passed", tone: "green", means: "Nothing to do." },
  INFO: { word: "Note", many: "Notes", tone: "neutral", means: "Good to know. Nothing to do." },
};
export const SEVERITIES: Severity[] = ["RED", "NEEDS_INPUT", "AMBER", "INFO", "GREEN"];
export const OPEN: Severity[] = ["RED", "NEEDS_INPUT", "AMBER"];

export const CATEGORY: Record<string, string> = {
  ELIGIBILITY: "May you make this issue?", OFFER_STRUCTURE: "How the issue is built", EXCHANGE_REVIEW: "What exchanges send drafts back for",
  EVIDENCE: "Papers behind the statements", CONSISTENCY: "Do the figures agree?", COMPLETENESS: "Is anything missing?", ADVISORY: "Worth knowing",
};
/** In this order, then whatever a newer server adds: a new family of checks must never go unseen. */
export const categoriesOf = (findings: Finding[]): string[] => {
  const all = [...new Set(findings.map((f) => f.category))];
  return [...Object.keys(CATEGORY).filter((c) => all.includes(c)), ...all.filter((c) => !CATEGORY[c])];
};
export const mostSerious = (a: Finding, b: Finding): number => SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity);

/** The provision, one click from its text. */
export function Cite({ text, refs }: { text: string; refs?: string[] }) {
  if (!text) return null;
  const at = refs?.[0]?.split("#");
  return (
    <p className="ui-cite"><span aria-hidden>§ </span>
      {at?.length === 2 ? <Link prefetch={false} href={lawLink(at[0], at[1])}>{text}</Link> : text}
    </p>
  );
}

export function FindingRow({ f, schema, open, onFlip }: { f: Finding; schema: any; open: boolean; onFlip: () => void }) {
  const id = React.useId(), s = SEVERITY[f.severity], can = !!schema && f.severity !== "GREEN" && f.fields.length > 0;
  return (
    <div className="finding fi">
      <div className="top"><Badge tone={s.tone} dot>{s.word}</Badge><h4 className="fi-title">{f.title}</h4><span className="rid">{f.rule_id}</span></div>
      <p className="msg">{f.message}</p>
      <Cite text={f.citation} refs={f.refs} />
      {can && <button type="button" className="lk fi-open" aria-expanded={open} aria-controls={open ? id : undefined} onClick={onFlip}>{open ? "Close" : f.severity === "NEEDS_INPUT" ? "Answer here" : "Look at the values"}</button>}
      {can && open && <div className="fi-answer" id={id}><AnswerHere schema={schema} paths={f.fields} /></div>}
    </div>
  );
}

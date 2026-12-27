"use client";
/* The words of a law as they are printed: clause by clause with its label, tables as tables, and below each passage
   what was changed in it and what it said before. Nothing here changes a word. */
import React from "react";
import { Line, Piece, askedFor, earlier, fullName, lines } from "@/lib/clauses";
import type { Amendment } from "@/lib/law";
import { count, day } from "@/lib/humanise";
import "./law.css";

const say = (pieces: Piece[]) => pieces.map((p, i) => (p.marked ? <mark key={i}>{p.text}</mark> : p.text));
const NUMBER = /^[(₹\s-]*\d[\d,.]*[)%\s]*$/;

function Table({ rows }: { rows: Piece[][][] }) {
  const wide = Math.max(...rows.map((r) => r.length));
  const text = (cell?: Piece[]) => cell?.map((p) => p.text).join("") ?? "";
  const head = rows.length > 1 && !rows[0].some((c) => NUMBER.test(text(c)));
  const body = rows.slice(head ? 1 : 0);
  // A column of figures is set flush right, so that their digits stand below each other.
  const figures = Array.from({ length: wide }, (_, i) => { const all = body.map((r) => text(r[i])).filter(Boolean); return all.length > 0 && all.every((t) => NUMBER.test(t)); });
  const line = (row: Piece[][], Cell: "td" | "th") => Array.from({ length: wide }, (_, i) => (
    <Cell key={i} {...(Cell === "th" ? { scope: "col" } : {})} className={figures[i] ? "is-figure" : NUMBER.test(text(row[i])) ? "is-number" : undefined}>{say(row[i] ?? [])}</Cell>
  ));
  return (
    <div className="lt-table" role="region" aria-label="Table" tabIndex={0}>
      <table>
        {head && <thead><tr>{line(rows[0], "th")}</tr></thead>}
        <tbody>{body.map((r, i) => <tr key={i}>{line(r, "td")}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Lines({ all, inside, asked }: { all: Line[]; inside: boolean; asked: Set<Line> }) {
  const out: React.ReactNode[] = [];
  for (let i = 0; i < all.length; i++) {
    if (all[i].cells) {
      const from = i;
      while (all[i + 1]?.cells) i++;
      out.push(<Table key={from} rows={all.slice(from, i + 1).map((l) => l.cells!)} />);
      continue;
    }
    const l = all[i];
    out.push(
      <p key={i} className={`lt-line${l.label ? " has-label" : inside ? " is-under" : ""}${asked.has(l) ? " is-asked" : ""}`} style={{ "--d": l.depth } as React.CSSProperties}>
        {l.label && <span className="lt-label">{l.label} </span>}<span>{say(l.pieces)}</span>
      </p>);
    inside ||= !!l.label;
  }
  return <>{out}</>;
}

/** `spans` says which characters to mark, `asked` which clause the reader came for. `before` and `after` put something above and below a passage. What is `long`
 *  is laid out only as far as it is on the screen. */
export function LawText({ passages, asked = "", before, after, long }: {
  passages: { text: string; spans?: [number, number][] }[]; asked?: string; before?: (i: number) => React.ReactNode; after?: (i: number) => React.ReactNode; long?: boolean;
}) {
  const set = React.useMemo(() => lines(passages), [passages]), here = React.useMemo(() => askedFor(set, asked), [set, asked]);
  let inside = false;                                       // whether a clause with a label came before
  return (
    <div className={`lt${long ? " is-long" : ""}`}>
      {set.map((all, i) => {
        const was = inside;
        inside ||= all.some((l) => l.label);
        return <div key={i} className="lt-part">{before?.(i)}<Lines all={all} inside={was} asked={here} />{after?.(i)}</div>;
      })}
    </div>
  );
}

const Before = ({ text }: { text: string }) => { const passages = React.useMemo(() => [{ text }], [text]); return <LawText passages={passages} />; };
const DID: Record<string, string> = { inserted: "Added", substituted: "Changed", omitted: "Taken out", renumbered: "Renumbered", numbered: "Numbered", moved: "Moved", renamed: "Renamed" };
/** "(Second Amendment) 2025" → "the Second Amendment Regulations, 2025" */
const amending = (by: string | undefined, rules: boolean): string => {
  const m = /^\((.+)\) (\d{4})$/.exec(by ?? "");
  return m ? `the ${m[1]} ${rules ? "Rules" : "Regulations"}, ${m[2]}` : by ? `the amendment of ${by}` : "";
};

/** What was changed in a passage, in one quiet line that opens. */
export function Changed({ all, rules }: { all?: Amendment[]; rules: boolean }) {
  if (!all?.length) return null;
  const last = all.map((a) => a.wef ?? "").sort().pop();
  return (
    <details className="lt-was">
      <summary>{all.length === 1 ? "Changed" : count(all.length, "change")}{last && (all.length === 1 ? ` on ${day(last)}` : `, the last on ${day(last)}`)}</summary>
      <ul>
        {all.map((a, i) => {
          const before = earlier(a.prior ?? a.priorWords ?? ""), by = amending(a.by, rules);
          return (
            <li key={i}>
              {a.at && <b>{fullName(a.at)}: </b>}
              {a.action === "ended" ? `Applied only from ${day(a.wef)} to ${day(a.until)}` : (DID[a.action] ?? "Changed") + (a.wef ? ` with effect from ${day(a.wef)}` : "")}{by && ` by ${by}`}.
              {/[\p{L}\p{N}]/u.test(before) && <div className="lt-prior"><span>{a.action === "ended" ? "It said" : a.prior ? "It read" : a.action === "omitted" ? "The words were" : "In place of"}</span>{" "}<Before text={before} /></div>}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

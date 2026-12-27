"use client";
/* One source of an answer: what it is, whether it is law, the words that answer, and the way to the original. */
import React, { useMemo, useState } from "react";
import Link from "next/link";
import { AnswerSource, nameOf, refOf } from "@/lib/ask";
import { calm, excerpt, whereIn } from "@/lib/clauses";
import { count, day } from "@/lib/humanise";
import { lawLink, STATUS } from "@/lib/law";
import { useViewer } from "../files/PageViewer";
import { Changed, LawText } from "../law/words";
import { Badge } from "../ui";

/** `proof` is the quotation of the sentence that somebody wants to see proved. The line under the name is ours, in plain words, where
 *  there is one; `ownTitle` asks for the source's own. What stands in the document face is always the source's. */
export function Source({ s, numbered, proof = "", ownTitle }: { s: AnswerSource; numbered?: boolean; proof?: string; ownTitle?: boolean }) {
  const [open, setOpen] = useState(false), view = useViewer(), file = s.kind === "document";
  const { short, long, words } = useMemo(() => {
    const own = proof ? whereIn(s.text, proof) : [], spans = own.length ? own : s.quote, all = [...s.text];
    const said = spans.map(([a, b]) => all.slice(a, b).join("")).join("\n").split("\n");
    return { short: excerpt(s.text, s.quote, own), long: [{ text: s.text, spans }], words: said.reduce((a, b) => (b.length > a.length ? b : a)).slice(0, 300) };
  }, [s, proof]);
  const path = s.heading.split(" > ").filter(Boolean), title = file ? path.join(", ") : (!ownTitle && s.topic) || calm(path[path.length - 1] ?? "");
  const all = short.whole && !short.parts.some((p) => p.spans.length);       // the provision is the answer: there is nothing to mark in it
  return (
    <section className="as" id={`as-${s.n}`} tabIndex={-1} aria-label={`${numbered ? `Source ${s.n}: ` : ""}${nameOf(s)}`}>
      <header>
        <h3>{numbered && <span className="as-n">{s.n}</span>}{nameOf(s)}{file && <span className="as-page">, page {s.page}</span>}</h3>
        <Badge tone={STATUS[s.status].tone} dot>{STATUS[s.status].label}</Badge>
      </header>
      {title && title !== nameOf(s) && <p className="as-title">{title}</p>}
      <blockquote className="as-text" lang={s.language && s.language !== "en" ? s.language : undefined}>
        <LawText passages={open ? long : short.parts} before={(i) => (i > 0 ? <p className="as-cut">…</p> : null)} />
      </blockquote>
      {!file && <Changed all={s.amendments} rules={s.source === "scrr-1957"} />}
      <p className="as-from">
        {!short.whole && <button type="button" className="lk" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Show only the answer" : "Show the whole passage"}</button>}
        {file ? <button type="button" className="lk" onClick={() => view({ doc: s.doc!, name: s.title, page: s.page, quote: proof || s.find || words })}>See the page</button>
          : <Link prefetch={false} href={lawLink(s.source!, refOf(s), all ? "" : words)}>Read it in its place</Link>}
        {s.url && <a href={s.url} target="_blank" rel="noreferrer">On SEBI&rsquo;s site, page {s.page}<span className="sr-only"> (opens in a new tab)</span></a>}
        {!file && <span>{s.title}{s.asOf && `, ${s.status === "in_force" ? "as amended up to" : s.status === "notes" ? "written on" : "of"} ${day(s.asOf)}`}</span>}
      </p>
    </section>
  );
}

/** What came nearest when nothing answers. It must not look like an answer, so it stays closed until somebody asks for it. */
export function Nearest({ sources }: { sources: AnswerSource[] }) {
  if (!sources.length) return null;
  return (
    <details className="ak-near">
      <summary>{count(sources.length, "passage comes", "passages come")} nearest, but probably {sources.length === 1 ? "does" : "do"} not answer it</summary>
      {sources.map((s) => <Source key={s.n} s={s} />)}
    </details>
  );
}

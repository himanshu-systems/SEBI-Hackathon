"use client";
/* Every number the checks compare with, the words it was taken from, and what it will be. */
import React, { useMemo, useState } from "react";
import { count, day } from "@/lib/humanise";
import { law, LawNumber, quantity } from "@/lib/law";
import { useAnswer } from "@/lib/useAnswer";
import { Card, Field, Input } from "../ui";
import { RowsSkeleton } from "../Loading";
import { Trouble } from "../studio/Step";
import { To } from "./links";
import "./law.css";

const GROUPS: { basis: string; title: string; sub: string }[] = [
  { basis: "law", title: "From the law", sub: "Only these can stop a draft. Each stands in the text word for word, and a test compares the two." },
  { basis: "exchange", title: "From the exchanges and from practice", sub: "Listing criteria the exchanges publish and what the market is used to. They lead to a question, never to a stop." },
  { basis: "coming", title: "Only in the decided changes", sub: "Used for the comparison with the coming rules and for nothing else." },
];

export function Numbers() {
  const got = useAnswer("all", law.numbers);
  const [typed, setTyped] = useState("");
  const shown = useMemo(() => {
    const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
    return (got.data?.numbers ?? []).filter((n) => { const s = `${n.name} ${n.provision} ${n.source} ${n.quote} ${quantity(n.value, n.unit)}`.toLowerCase(); return words.every((w) => s.includes(w)); });
  }, [got.data, typed]);
  const groups = GROUPS.map((g) => ({ ...g, rows: shown.filter((n) => (n.basis ?? "law") === g.basis) })).filter((g) => g.rows.length);
  return (
    <>
      <div className="ln-find"><Field label="Find a number" htmlFor="number-find"><Input id="number-find" type="search" value={typed} placeholder="lock-in" onChange={(e) => setTyped(e.target.value)} /></Field>
        <p role="status">{got.data && (typed ? count(shown.length, "number") : `${got.data.numbers.filter((n) => n.basis !== "coming").length} numbers in use`)}</p></div>
      <Trouble problem={got.problem} retry={got.retry} what="The numbers could not be loaded" />
      {!got.data && !got.problem && <Card><RowsSkeleton n={8} sev={false} /></Card>}
      {got.data && !shown.length && <Card><p className="lc-none">No number has “{typed}” in its name, its provision or its words. <button type="button" className="lk" onClick={() => setTyped("")}>Show all</button></p></Card>}
      {groups.map((g) => (
        <Card key={g.basis} className="lc-card" title={g.title} subtitle={g.sub} pad={false}>
          <ul className="ln-list">{g.rows.map((n) => <Row key={n.id} n={n} />)}</ul>
        </Card>
      ))}
    </>
  );
}

function Row({ n }: { n: LawNumber }) {
  const coming = n.basis === "coming";
  return (
    <li className="ln-row">
      <div className="ln-what">
        <h3>{n.name}</h3>
        {n.quote ? <blockquote>“{n.quote}”</blockquote> : n.note && <p>{n.note}</p>}
        <p className="ln-from">
          {n.ref ? <To source={n.source} name={n.provision || n.ref} /> : n.source}
          {n.from && <span>since {day(n.from)}</span>}
          {n.before != null && <span>{quantity(n.before, n.unit)} before that</span>}
          {n.approvedBy && <span>confirmed by {n.approvedBy}</span>}
        </p>
      </div>
      <div className="ln-value">
        {!coming && <b>{quantity(n.value, n.unit)}</b>}
        {(n.changes || coming) && <span className="ln-then">{n.then == null ? "falls away once the change is law" : <>{coming && <b>{quantity(n.then, n.unit)}</b>}{coming ? " once the change is law" : `${quantity(n.then, n.unit)} once the change is law`}</>}</span>}
      </div>
    </li>
  );
}

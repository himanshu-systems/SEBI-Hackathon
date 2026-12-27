"use client";
/* What SEBI's Board has decided and what is not law yet: every change beside today's rule, and what it does to this company. */
import React from "react";
import Link from "next/link";
import { useDraft, isEmptyCompany } from "@/lib/draft";
import { useAnswer } from "@/lib/useAnswer";
import { count, day } from "@/lib/humanise";
import { Change, law, lawLink, RegimeRow } from "@/lib/law";
import { Badge, Card, Notice } from "../ui";
import { RowsSkeleton } from "../Loading";
import { SEVERITY } from "../studio/Finding";
import { Trouble } from "../studio/Step";
import { Provisions } from "./links";
import "./law.css";

function NowThen({ now, then }: { now: React.ReactNode; then: React.ReactNode }) {
  return <dl className="lc-pair"><div><dt>Today</dt><dd>{now}</dd></div><div><dt>Decided</dt><dd>{then}</dd></div></dl>;
}

const InWords = ({ c }: { c: Change }) => <blockquote>“{c.quote}” <Link prefetch={false} href={lawLink(c.decision, "")}>Read the whole decision</Link></blockquote>;

function Coming({ c }: { c: Change }) {
  return (
    <section className="lc-one" id={c.id}>
      <h3>{c.title}</h3>
      <NowThen now={c.now} then={c.then} />
      {c.note && <p className="lc-note">{c.note}</p>}
      {c.affects.length > 0 && <p className="lc-note">Changes <Provisions refs={c.affects} />.</p>}
      <details className="lt-was"><summary>In SEBI&rsquo;s words</summary><InWords c={c} /></details>
    </section>
  );
}

/** Beside a provision or an answer that is about to change: what it will be. One line each until somebody asks, or all `open`. */
export function ComingHere({ changes, open: shown, days, heading = "" }: { changes: Change[]; open?: boolean; days?: number; heading?: string }) {
  const open = changes.filter((c) => !c.notified);
  if (!open.length) return null;
  return (
    <section className="lc-here" aria-label={heading || "What SEBI has decided to change here"}>
      {heading && <h3>{heading}</h3>}
      <p><Badge tone="amber" dot>Decided, not yet law</Badge> <span>SEBI&rsquo;s Board decided this on {day(open[0].decided)}. Today&rsquo;s rule applies until it is published in the Gazette{days ? `, and for ${days} days after that a company may choose between the two` : ""}.</span></p>
      {open.map((c) => (
        <details key={c.id} className="lt-was" open={shown}><summary>{c.title}</summary><NowThen now={c.now} then={c.then} />{c.note && <p className="lc-note">{c.note}</p>}<InWords c={c} /></details>
      ))}
    </section>
  );
}

const TOPICS: Record<string, string> = { eligibility: "Who may list", offer: "How the issue is made", "use of money": "What the money is for", "lock-in": "Lock-in", "after listing": "After listing" };
const EFFECT: Record<RegimeRow["effect"], { word: string; tone: "green" | "amber" | "neutral" }> = {
  easier: { word: "Easier for you", tone: "green" }, harder: { word: "Harder for you", tone: "amber" }, different: { word: "Different", tone: "neutral" },
};

export function Changes() {
  const draft = useDraft(), issuer = draft?.issuer && !isEmptyCompany(draft.issuer) ? draft.issuer : null;
  const listed = useAnswer("all", law.changes);
  const compared = useAnswer(issuer, law.compare, 400);
  const all = listed.data?.changes ?? [], days = listed.data?.transition.days, open = all.filter((c) => !c.notified);
  const topics = [...new Set([...Object.keys(TOPICS), ...all.map((c) => c.topic)])].filter((t) => all.some((c) => c.topic === t));
  const name = issuer?.identity?.legalName;
  return (
    <>
      <Trouble problem={listed.problem} retry={listed.retry} what="The decided changes could not be loaded" />
      {listed.loading && !listed.data && <Card><RowsSkeleton n={6} sev={false} /></Card>}
      {open.length > 0 && (
        <Notice tone="amber" word={`Decided on ${day(open[0].decided)}, not yet law`}>
          {" "}SEBI&rsquo;s Board has agreed to change the rules for SME issues in {count(open.length, "way")}. The changes start when SEBI publishes them in the Gazette. For {days} days after that, a company may choose between today&rsquo;s rules and the new ones.{" "}
          <Link prefetch={false} href={lawLink(open[0].decision, "")}>Read the decision</Link>
        </Notice>
      )}
      {all.length > 0 && !open.length && <Notice word="These changes are law now">They were decided on {day(all[0].decided)} and have been notified since.</Notice>}

      <Card className="lc-card" title={name ? `What this would change for ${name}` : "What this would change for your company"}
        subtitle={compared.data ? said(compared.data.counts) : issuer ? undefined : "The same checks, once under today's rules and once under the decided ones."}>
        <Trouble problem={compared.problem} retry={compared.retry} what="The comparison could not be made" />
        {draft && !issuer && <p className="lc-none">There is no draft yet. <Link href="/studio">Begin one</Link>, and this shows what each change means for your company.</p>}
        {(!draft || (issuer && !compared.data && !compared.problem)) && <RowsSkeleton n={4} sev={false} />}
        {compared.data?.rows.map((r) => (
          <section key={r.ruleId} className="lc-one">
            <header><h3>{r.title}</h3><Badge tone={EFFECT[r.effect].tone} dot>{EFFECT[r.effect].word}</Badge></header>
            <NowThen now={<Said {...r.now} />} then={<Said {...r.then} />} />
            <p className="lc-note">{r.now.differs && "What is the same in both is left out. "}{r.refs.length > 0 && <>Rests on <Provisions refs={r.refs} />.</>}</p>
          </section>
        ))}
        {compared.data && !compared.data.rows.length && <p className="lc-none">Nothing. Every check comes out the same under both.</p>}
      </Card>

      {topics.map((t) => (
        <Card key={t} className="lc-card" title={TOPICS[t] ?? t}>
          {all.filter((c) => c.topic === t).map((c) => <Coming key={c.id} c={c} />)}
        </Card>
      ))}
    </>
  );
}

const said = (n: Record<RegimeRow["effect"], number>): string => {
  const parts = [n.easier && `${n.easier} easier`, n.harder && `${n.harder} harder`, n.different && `${n.different} different`].filter(Boolean) as string[];
  return parts.length ? `${parts.join(", ")}. Both are checked with the figures in your draft.` : "";
};
function Said({ severity, message, differs }: RegimeRow["now"]) {
  const s = severity ? SEVERITY[severity] : null;
  return <>{s && <b className={`lc-sev t-${s.tone}`}>{s.word}. </b>}{differs ?? message}</>;
}

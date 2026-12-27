"use client";
/* Whether the texts here are still the ones on SEBI's site. When one is newer: what changed in it, word by word, which
   checks rest on it, and the two steps a person has to take before the program uses it. */
import React, { useEffect, useState } from "react";
import { said } from "@/lib/http";
import { count, day, moment } from "@/lib/humanise";
import { Impact, law, LawSource, quantity, STATUS, Updates as State } from "@/lib/law";
import type { Answer } from "@/lib/useAnswer";
import { Badge, Button, Card, Field, Input, Notice } from "../ui";
import { RowsSkeleton } from "../Loading";
import { Fold, Trouble } from "../studio/Step";
import { To } from "./links";
import "./law.css";

export function Updates({ state, sources }: { state: Answer<State>; sources: Answer<{ sources: LawSource[] }> }) {
  const u = state.data;
  const [word, setWord] = useState("");
  const [problem, setProblem] = useState("");
  const [who, setWho] = useState({ by: "", key: "" });
  const again = () => { state.retry(); sources.retry(); };
  const { checking } = u ?? {}, { retry } = state;
  useEffect(() => { if (!checking) return; const t = setInterval(retry, 2000); return () => clearInterval(t); }, [checking, retry]);

  const check = async () => {
    setProblem(""); setWord("");
    try {
      const r = await law.checkNow();
      if (!r.started && r.checkedAt) setWord(`SEBI's site is asked at most once in ten minutes. The last answer is from ${moment(r.checkedAt)}.`);
      state.retry();
    } catch (e) { setProblem(said(e)); }
  };
  const doubts = u?.inDoubt.reduce((n, d) => n + d.refs.length, 0) ?? 0;
  const waiting = Object.values(u?.impact ?? {});
  return (
    <>
      <Trouble problem={state.problem} retry={state.retry} what="What is known about new texts could not be loaded" />
      <Trouble problem={problem} retry={check} what="SEBI's site was not checked" />
      <Card className="lc-card" title="Is anything newer on SEBI's site?" action={<Button variant="primary" loading={checking} onClick={check}>Check SEBI&rsquo;s site now</Button>}>
        <p className="lu-when" role="status">
          {!u ? "" : checking ? "Looking at SEBI's lists and reading what is new. A new text of the regulations takes about a minute." : u.checkedAt ? `Last checked ${moment(u.checkedAt)}.` : "Not checked yet since this server was set up."}
          {u && !checking && (u.watching ? " The server also looks by itself once a day." : " The daily check is switched off on this server.")}
          {word && ` ${word}`}
        </p>
        {u?.problem && !checking && <Notice tone="amber" word="Not everything could be checked">{u.problem}</Notice>}
        {u?.checkedAt && !checking && !waiting.length && !u.problem && <p className="lc-none">Nothing newer. The texts here are the ones SEBI publishes today.</p>}
      </Card>

      {doubts > 0 && <Notice tone="amber" word={`${count(doubts, "provision")} the checks use ${doubts === 1 ? "has" : "have"} changed`}>Until somebody has read the change below, the checks that rest on {doubts === 1 ? "it" : "them"} ask you to confirm instead of saying “Passed” or “Blocking”.</Notice>}
      {u && !u.canApprove && waiting.some((i) => !i.adoptedAt) && <Notice tone="amber" word="Nobody can confirm changes on this server yet">Whoever runs it has to set an administrator key first (the setting is called ADMIN_KEY).</Notice>}
      {waiting.map((i) => <Changed key={i.source + i.to} i={i} can={!!u?.canApprove} who={who} setWho={setWho} done={again} />)}

      <Card className="lc-card" title="The texts in this library" pad={false}>
        <Trouble problem={sources.problem} retry={sources.retry} what="The texts could not be listed" />
        {!sources.data && !sources.problem && <div className="lr-listwait"><RowsSkeleton n={8} sev={false} /></div>}
        <ul className="ln-list">
          {sources.data?.sources.map((s) => (
            <li key={s.id} className="lu-text">
              <div>
                <h3><To source={s.id} name="">{s.title}</To></h3>
                <p className="ln-from">
                  {s.as_of && <span>{s.kind === "regulation" || s.kind === "rules" ? "as amended up to" : s.kind === "notes" ? "written on" : "of"} {day(s.as_of)}</span>}
                  {s.page && <a href={s.page} target="_blank" rel="noreferrer">SEBI&rsquo;s page<span className="sr-only"> on {s.short} (opens in a new tab)</span></a>}
                </p>
                {s.problem && <p className="lu-problem">{s.problem}</p>}
              </div>
              <span className="lu-state">{s.newer && <Badge tone="amber" dot>Newer text of {day(s.latest)}</Badge>}<Badge tone={STATUS[s.status].tone} dot>{STATUS[s.status].label}</Badge></span>
            </li>
          ))}
        </ul>
      </Card>

      {!!u?.news.length && (
        <Card className="lc-card" title="News from SEBI about public issues" pad={false}>
          <ul className="ln-list">{u.news.map((n) => (
            <li key={n.url + n.title} className="lu-text"><div><h3><a href={n.url} target="_blank" rel="noreferrer">{n.title}<span className="sr-only"> (opens in a new tab)</span></a></h3><p className="ln-from"><span>{n.kind.replace(/^./, (c) => c.toUpperCase())}</span><span>{day(n.date)}</span></p></div>{n.new && <Badge tone="accent">New</Badge>}</li>
          ))}</ul>
        </Card>
      )}
      {!!u?.log.length && (
        <Card className="lc-card" title="What was confirmed here, and by whom" pad={false}>
          <ul className="ln-list">{[...u.log].reverse().map((l, k) => <li key={k} className="lu-text"><div><h3>{l.what}</h3><p className="ln-from"><span>{l.by}</span><span>{moment(l.at)}</span></p></div></li>)}</ul>
        </Card>
      )}
    </>
  );
}

type Who = { by: string; key: string };
interface Confirming { can: boolean; who: Who; setWho: (w: Who) => void; done: () => void }

const KIND = { added: "New", removed: "Removed", changed: "Changed" } as const;

function Changed({ i, can, who, setWho, done }: { i: Impact } & Confirming) {
  const ours = i.provisions.filter((p) => p.rules.length || p.sme), rest = i.provisions.filter((p) => !ours.includes(p));
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const adopt = async () => {
    setBusy(true); setProblem("");
    try { await law.adopt(i.source, who.by.trim(), who.key); done(); } catch (e) { setProblem(said(e)); } finally { setBusy(false); }
  };
  return (
    <Card className="lc-card" title={`${i.title}: the text of ${day(i.to)}`}
      subtitle={`${count(i.provisions.length, "provision")} ${i.provisions.length === 1 ? "is" : "are"} different from the text of ${day(i.from)}. ${i.rules.length ? `${count(i.rules.length, "check")} ${i.rules.length === 1 ? "rests" : "rest"} on what changed.` : "No check rests on what changed."}`}>
      {ours.map((p) => <Provision key={p.name + p.kind} p={p} source={i.source} />)}
      {rest.length > 0 && <Fold open={more} onFlip={() => setMore(!more)} head={`${count(rest.length, "other provision")} that ${rest.length === 1 ? "does" : "do"} not concern SME issues`}>{rest.map((p) => <Provision key={p.name + p.kind} p={p} source={i.source} />)}</Fold>}
      {i.adoptedAt
        ? <Notice tone="green" word="In use here">Confirmed by {i.adoptedBy} on {day(i.adoptedAt)}.</Notice>
        : can && (
          <form className="lu-form" onSubmit={(e) => { e.preventDefault(); void adopt(); }}>
            <h3>I have read these changes</h3>
            <p>From then on searches, quotations and links use the new text. Your name is kept with the date.</p>
            <Trouble problem={problem} retry={() => setProblem("")} what="The new text was not put to use" />
            <div className="lu-fields">
              <Whom who={who} setWho={setWho} id={i.source} />
              <Button type="submit" loading={busy} disabled={!who.by.trim() || !who.key}>Use the new text</Button>
            </div>
          </form>
        )}
      {i.numbers.length > 0 && (
        <section className="lu-numbers">
          <h3>{count(i.numbers.length, "number")} to look at again</h3>
          <p>The words these numbers were taken from are not in the new text any more.</p>
          {i.numbers.map((n) => <NewNumber key={n.id} n={n} i={i} can={can} who={who} setWho={setWho} done={done} />)}
        </section>
      )}
    </Card>
  );
}

function Whom({ who, setWho, id }: { who: Who; setWho: (w: Who) => void; id: string }) {
  return (
    <>
      <Field label="Your name" htmlFor={`by-${id}`}><Input id={`by-${id}`} value={who.by} maxLength={120} autoComplete="name" onChange={(e) => setWho({ ...who, by: e.target.value })} /></Field>
      <Field label="Administrator key" htmlFor={`key-${id}`}><Input id={`key-${id}`} type="password" value={who.key} autoComplete="off" onChange={(e) => setWho({ ...who, key: e.target.value })} /></Field>
    </>
  );
}

function Provision({ p, source }: { p: Impact["provisions"][number]; source: string }) {
  return (
    <section className="lc-one">
      <header><h3>{p.name}{p.heading && <span className="lu-heading"> {p.heading.split(" > ").pop()}</span>}</h3><Badge tone={p.kind === "removed" ? "amber" : "accent"}>{KIND[p.kind]}</Badge></header>
      {p.edits.map((e, k) => (
        <p key={k} className="lu-edit">{e.context && `… ${e.context} `}{e.before && <del><span className="sr-only">before: </span>{e.before}</del>}{e.before && e.after && " "}{e.after && <ins><span className="sr-only">now: </span>{e.after}</ins>}{e.rest && ` ${e.rest} …`}</p>
      ))}
      {p.rules.length > 0 && <p className="lc-note">Checks that rest on it: {p.rules.join(", ")}.{p.kind !== "added" && <> <To source={source} name={p.name}>The text in use here</To></>}</p>}
    </section>
  );
}

function NewNumber({ n, i, can, who, setWho, done }: { n: Impact["numbers"][number]; i: Impact } & Confirming) {
  const [value, setValue] = useState(n.suggested == null ? "" : String(n.suggested));
  const [gone, setGone] = useState(false);
  const [from, setFrom] = useState(n.effective || i.to);
  const [quote, setQuote] = useState(n.suggestedQuote);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [saved, setSaved] = useState("");
  const number = Number(value.replace(/[,\s]/g, "")), can2 = who.by.trim() && who.key && quote.trim() && from && (gone || (value.trim() && !isNaN(number)));
  const save = async () => {
    setBusy(true); setProblem("");
    try {
      await law.approve(n.id, { value: gone ? null : number, effective: from, quote: quote.trim(), source: `${i.source}#${n.ref}`, by: who.by.trim() }, who.key);
      setSaved(gone ? "No longer applies" : quantity(number, n.unit)); done();
    } catch (e) { setProblem(said(e)); } finally { setBusy(false); }
  };
  if (saved) return <Notice tone="green" word={`${n.name}: ${saved}`}>The checks use it from {day(from)}.</Notice>;
  return (
    <form className="lu-form" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <h4>{n.name}</h4>
      <p>So far {quantity(n.value, n.unit)}, from {n.ref.replace(/^Reg /, "Regulation ")}: “{n.quote}”</p>
      {can && (
        <>
          <Trouble problem={problem} retry={() => setProblem("")} what="The number was not saved" />
          <div className="lu-fields">
            <Field label={`New value, in ${n.unit}`} htmlFor={`v-${n.id}`} hint={n.suggested != null ? "Read from the new text. Compare it with the words beside it." : undefined}>
              <Input id={`v-${n.id}`} inputMode="decimal" value={gone ? "" : value} disabled={gone} onChange={(e) => setValue(e.target.value)} /></Field>
            <Field label="In force from" htmlFor={`f-${n.id}`}><Input id={`f-${n.id}`} type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
            <label className="lu-gone"><input type="checkbox" checked={gone} onChange={(e) => setGone(e.target.checked)} /> The law sets no such number any more</label>
          </div>
          <Field label="The words of the new text that say so" htmlFor={`q-${n.id}`}><textarea id={`q-${n.id}`} className="ui-input" rows={3} maxLength={2000} value={quote} onChange={(e) => setQuote(e.target.value)} /></Field>
          <div className="lu-fields"><Whom who={who} setWho={setWho} id={n.id} /><Button type="submit" loading={busy} disabled={!can2}>Use this number</Button></div>
        </>
      )}
    </form>
  );
}

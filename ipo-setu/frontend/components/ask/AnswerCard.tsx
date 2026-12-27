"use client";
/* An answer: the words of its sources first, or a short text whose every sentence leads to the words it rests on. What
   is not law, what is only decided and what nobody has said is never made to look like the rest. */
import React, { useEffect, useId, useState } from "react";
import Link from "next/link";
import { Answer, asText, AnswerSource, DraftAnswer, nameOf, Sentence, Where } from "@/lib/ask";
import { useNote } from "@/lib/draft";
import { capital, count } from "@/lib/humanise";
import { quantity } from "@/lib/law";
import { loadSchema } from "@/lib/model";
import { ComingHere } from "../law/Changes";
import { To } from "../law/links";
import { AnswerHere } from "../studio/Answers";
import { FindingRow } from "../studio/Finding";
import { FormProvider, From } from "../studio/form";
import { Badge, Button, Notice } from "../ui";
import { Nearest, Source } from "./Source";
import type { useAsk } from "./useAsk";

/* ------------------------------------------------------------- what the AI wrote */

/** The mark behind a sentence. It leads to the exact words the sentence rests on. */
function Mark({ s, sources, show }: { s: Sentence; sources: Map<number, string>; show: (s: Sentence) => void }) {
  return <button type="button" className="ak-mark" aria-label={`Source ${s.source}: ${sources.get(s.source) ?? "what the draft says"}`} onClick={() => show(s)}>{s.source}</button>;
}

function Written({ a, show }: { a: Answer; show: (s: Sentence) => void }) {
  const w = a.written!, names = new Map([...a.sources.map((s) => [s.n, nameOf(s)] as const), ...w.sources.map((s) => [s.n, s.about] as const)]);
  const used = w.sources.filter((s) => w.sentences.some((x) => x.source === s.n));
  return (
    <section className="ak-written" aria-label="Short answer">
      <p className="ak-text" lang={w.language || undefined}>
        {w.sentences.map((s, i) => (
          <React.Fragment key={i}>{s.text}&#8288;<Mark s={s} sources={names} show={show} />{s.notYetLaw && <> <Badge tone="amber">Not yet law</Badge></>}{" "}</React.Fragment>
        ))}
      </p>
      {w.missing && <p className="ak-missing"><b>What the sources do not say:</b> {w.missing}</p>}
      <p className="ak-by">Written by AI ({w.engine.model}) from the numbered sources below. Every sentence was checked against the words it quotes. Read those before you rely on it.</p>
      {used.length > 0 && (
        <ul className="ak-used">
          {used.map((s) => <li key={s.n} id={`as-${s.n}`} tabIndex={-1}><span className="as-n">{s.n}</span><span><b>{s.about}:</b> {s.text}</span></li>)}
        </ul>
      )}
      {w.dropped.length > 0 && (
        <details className="lt-was">
          <summary>{count(w.dropped.length, "sentence")} left out, because {w.dropped.length === 1 ? "it" : "they"} could not be proved</summary>
          <ul>{w.dropped.map((d, i) => <li key={i}>“{d.text}” <span className="ak-why">{d.why}.</span></li>)}</ul>
        </details>
      )}
    </section>
  );
}

/* -------------------------------------------------------------- what the draft says */

function Value({ v, first, schema }: { v: DraftAnswer; first: boolean; schema: any }) {
  const [open, setOpen] = useState(false), id = useId(), note = useNote(v.path);
  const what = capital(`${v.label}${v.of ? `, ${v.of}` : ""}`);
  return (
    <li className={first ? "is-first" : undefined}>
      <p className="ak-shown">{v.shown}</p>
      <p className="ak-what">{what}</p>
      <p className="ak-of">
        {v.path ? <button type="button" className="lk" aria-expanded={open} aria-controls={open ? id : undefined} aria-label={`${open ? "Close" : "Change"}: ${what}`} disabled={!schema} onClick={() => setOpen(!open)}>{open ? "Close" : "Change"}</button>
          : <span>Worked out from the figures in your draft</span>}
        <From note={note} />
      </p>
      {open && schema && <div className="ak-field" id={id}><AnswerHere schema={schema} paths={[v.path]} /></div>}
    </li>
  );
}

/* ------------------------------------------------------------------- the whole answer */

const SEARCHED: Record<Where, string> = { all: "", law: "in the law", documents: "in your files and your draft" };

export function AnswerCard({ asked, where, stale, everywhere, noFiles }: {
  asked: ReturnType<typeof useAsk>; where: Where;
  /** What has changed since the answer was given: "your draft", "your files". */
  stale: string; everywhere: () => void; noFiles: boolean;
}) {
  const { got, doing, problem, retry, stop } = asked, a = got!.answer;
  const [schema, setSchema] = useState<any>(null), [open, setOpen] = useState<string | null>(null);
  const [proof, setProof] = useState<Sentence | null>(null), [copied, setCopied] = useState("");
  const wanted = a.answers.length > 0 || a.checks.length > 0;
  useEffect(() => { if (wanted) loadSchema().then(setSchema, () => {}); }, [wanted]);
  useEffect(() => { setProof(null); setCopied(""); }, [a]);
  useEffect(() => {
    if (!proof) return;
    const at = document.getElementById(`as-${proof.source}`);
    at?.focus({ preventScroll: true });
    at?.scrollIntoView({ block: "nearest" });
  }, [proof]);

  const copy = async () => { try { await navigator.clipboard.writeText(asText(a)); setCopied("Copied"); } catch { setCopied("The browser did not allow copying"); } };
  const old = a.numbers.some((n) => n.approvedBy);            // our own line was written for the number of before
  const answers = a.answers.length > 0 && (
    <section key="draft" className="ak-part" aria-label="From your draft">
      <h3 className="ak-h3">From your draft</h3>
      <ul className="ak-values">{a.answers.map((v, i) => <Value key={`${v.path} ${v.label} ${v.of}`} v={v} first={!i} schema={schema} />)}</ul>
    </section>
  );
  const numbers = a.numbers.length > 0 && (
    <dl key="numbers" className="ak-numbers">
      {a.numbers.map((n) => <div key={n.id}><dt>{n.name}</dt><dd><b>{quantity(n.value, n.unit)}</b> <To source={n.source} name={n.provision} /></dd></div>)}
    </dl>
  );
  const sources = a.sources.map((s: AnswerSource) => <Source key={`${s.kind} ${s.id}`} s={s} numbered={!!a.written} proof={proof?.source === s.n ? proof.quote : ""} ownTitle={old} />);
  const coming = a.coming.length > 0 && (
    <section key="coming" className="ak-part">
      <ComingHere changes={a.coming} open={a.coming.length < 3} days={a.transition?.days} heading={a.leads === "coming" ? "What will change" : ""} />
    </section>
  );
  const checks = a.checks.length > 0 && (
    <section key="checks" className="ak-part">
      <h3 className="ak-h3">What the checks say about your draft</h3>
      {a.checks.map((f, i) => { const key = `${f.rule_id} ${i}`; return <FindingRow key={key} f={f} schema={schema} open={open === key} onFlip={() => setOpen(open === key ? null : key)} />; })}
    </section>
  );
  const parts = a.leads === "answers" ? [answers, ...sources, numbers, coming, checks] : a.leads === "coming" ? [...sources, coming, numbers, answers, checks] : [numbers, ...sources, answers, coming, checks];

  return (
    <FormProvider value={{ schema }}>
    <article className="ui-card ak-card" aria-labelledby="ak-title" aria-busy={doing === "looking"}>
      <header className="ak-head">
        <h2 id="ak-title" lang={a.language.slice(0, 2)}>{a.question}</h2>
        {a.understoodAs && <p className="ak-as">Searched for: {a.understoodAs}</p>}
      </header>
      {stale && <Notice tone="amber" word={`${stale} changed since this answer`} action={<Button size="sm" onClick={retry}>Ask again</Button>}>it may say something else now.</Notice>}
      {problem && <Notice tone="red" word="The answer could not be renewed" action={<Button size="sm" onClick={retry}>Try again</Button>}>{problem}</Notice>}
      {a.note && <Notice tone="amber" word="Please note">{a.note}</Notice>}
      {doing === "writing" && (
        <p className="ak-doing" role="status"><span className="working-spin" aria-hidden />Writing a short answer from these sources. <button type="button" className="lk" onClick={stop}>Stop</button></p>
      )}
      {doing === "stopped" && <p className="ak-doing" role="status">Stopped. <button type="button" className="lk" onClick={retry}>Write the short answer</button></p>}
      {a.writtenProblem && !doing && <p className="ak-doing" role="status">{a.writtenProblem}</p>}
      {a.written && <Written a={a} show={setProof} />}

      {a.status === "not_covered" ? (
        <>
          <p className="ak-none"><b>Nothing here answers this{SEARCHED[where] && ` ${SEARCHED[where]}`}.</b> {a.why}</p>
          <ul className="ak-ways">
            {where !== "all" && <li><button type="button" className="lk" onClick={everywhere}>Look in everything</button></li>}
            {noFiles && <li>If it is about your company, <Link href="/documents">upload your papers</Link> first. They are searched too.</li>}
            <li>Ask about one thing at a time, in a whole sentence.</li>
          </ul>
          <Nearest sources={a.sources} />
        </>
      ) : parts}

      <footer className="ak-foot">
        {a.status === "answered" && <><button type="button" className="lk" onClick={copy}>Copy the answer with its sources</button><span role="status">{copied}</span></>}
        {a.status === "answered" && !a.written && <span>These are the sources&rsquo; own words. No AI was used.</span>}
      </footer>
    </article>
    </FormProvider>
  );
}

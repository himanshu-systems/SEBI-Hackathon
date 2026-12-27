"use client";
/* The texts of the document. A draft becomes part of the document only when a person has read and accepted it, and what
   is kept then has a marker in place of every figure, so the document always prints today's. */
import React, { useMemo, useRef, useState } from "react";
import { api, NarrativeResult, NarrativeSection, Segment } from "@/lib/api";
import { changeDraft, changeIssuer, fingerprint, Paragraph, useDraft, useValue } from "@/lib/draft";
import { count, day, humanisePath, sentence, UNSOURCED_HINT } from "@/lib/humanise";
import { originOf, withValue } from "@/lib/paths";
import { closeTest, draftTexts, keepMyName, myName, TEXTS, useDrafting, writer } from "@/lib/texts";
import { useAnswer } from "@/lib/useAnswer";
import { STAGES, Working } from "../Loading";
import { Badge, Button, Confirm, Input, Notice } from "../ui";
import { AnswerHere } from "./Answers";
import { PlainField } from "./boxes";
import { FormProvider, From } from "./form";
import { Step, StepProps, Trouble } from "./Step";
import { InUnitOf } from "./unit";

type Text = (typeof TEXTS)[number];
type Raw = Paragraph[];
const rawOf = (s: NarrativeSection): Raw => s.paragraphs.map((p) => ({ topic: p.topic, text: p.raw }));
const plainOf = (s: NarrativeSection): Raw => s.paragraphs.map((p) => ({ topic: p.topic, text: p.text }));

export function NarrativeStep({ issuer, ai, schema, go }: StepProps & { schema: any }) {
  const draft = useDraft(), { running, problem, test } = useDrafting();
  const [name, setName] = useState(myName), [noName, setNoName] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  const made = draft?.narrative, by = made?.result.generatedBy;
  /** Everything that is printed as the company's own words has somebody who read it. */
  const reader = (): string | null => {
    const n = name.trim();
    if (!n) { setNoName(true); field.current?.focus(); return null; }
    return n;
  };
  return (
    <FormProvider value={{ schema }}>
      <Step at={5} title="The texts" onNext={() => go(6)}
            sub={<>{ai?.live ? `Drafted by ${ai.model}` : "Put together by fixed rules, because no AI is connected"}, from your data only. Whoever drafts writes no figures: each one is put in from your data, and a figure that is not in it is marked. Nothing goes into the document until you accept it.</>}>
        <div className="st-filters">
          <Button variant={made ? "secondary" : "primary"} loading={running === "draft"} disabled={!!running} onClick={() => void draftTexts(issuer, false)}>{made ? "Draft the texts again" : "Draft the texts"}</Button>
          <Button variant="ghost" loading={running === "test"} disabled={!!running} onClick={() => void draftTexts(issuer, true)}>Test the checks with false sentences</Button>
        </div>
        {running && <Working stages={[...STAGES.narrative]} />}
        {problem && <Notice tone="red" word="The texts were not drafted">{problem}</Notice>}
        {test && <Test result={test} />}
        {by?.degradedFrom && (
          <Notice tone="amber" word={`${sentence(by.degradedFrom)} did not answer`}>{by.degradedReason ? `${by.degradedReason} ` : ""}The program’s own wording was used instead. The figures are the same.</Notice>
        )}
        <div className="uf nt-name">
          <label className="uf-label" htmlFor="nt-name">Read and accepted by</label>
          <Input id="nt-name" ref={field} value={name} invalid={noName} placeholder="Your name" maxLength={200} autoComplete="name" aria-describedby="nt-name-hint"
                 onChange={(e) => { setName(e.target.value); setNoName(false); keepMyName(e.target.value); }} />
          <p id="nt-name-hint" className={noName ? "uf-error" : "uf-hint"} role={noName ? "alert" : undefined}>{noName ? "Write your name first. It is recorded with the text you accept." : "Recorded with every text you accept."}</p>
        </div>
        {TEXTS.map((t) => <TextOf key={t.section} t={t} issuer={issuer} schema={schema} reader={reader}
          drafted={made?.result.sections.find((s) => s.section === t.section)} from={made?.from} at={made?.at} writing={draft?.writing?.[t.section]} />)}
      </Step>
    </FormProvider>
  );
}

/** Held against today's data: figures filled in anew, and whatever does not hold any more is marked. */
function useChecked(issuer: any, section: string, paragraphs: Raw | null) {
  const about = useMemo(() => (paragraphs?.length ? { issuer, section, paragraphs } : null), [issuer, section, paragraphs]);
  return useAnswer(about, (a) => api.narrativeCheck(a.issuer, a.section, a.paragraphs), 800);
}

const setWriting = (all: Record<string, Raw> | undefined, section: string, text?: Raw) => {
  const next = { ...all }; if (text) next[section] = text; else delete next[section];
  changeDraft({ writing: Object.keys(next).length ? next : undefined });
};

function TextOf({ t, issuer, schema, drafted, from, at, writing, reader }: {
  t: Text; issuer: any; schema: any; drafted?: NarrativeSection; from?: string; at?: string; writing?: Raw; reader: () => string | null;
}) {
  const draft = useDraft(), own = useValue(`narrative.${t.key}`), path = `narrative.${t.key}`;
  const mine: Raw | null = own?.paragraphs?.length ? own.paragraphs : null;
  const newer = !!drafted?.paragraphs.length && (!mine || String(at) > String(own.acceptedAt ?? ""));
  const outdated = useMemo(() => newer && from !== fingerprint(issuer), [newer, from, issuer]);
  const draftRaw = useMemo(() => (drafted ? rawOf(drafted) : null), [drafted]);
  const kept = useChecked(issuer, t.section, mine), again = useChecked(issuer, t.section, outdated ? draftRaw : null);
  const [looking, setLooking] = useState(false);

  const accept = (text: Raw, by: string) => {
    const who = reader();
    if (!who) return;
    const paragraphs = text.filter((p) => p.text.trim()).map((p) => ({ topic: p.topic ?? "", text: p.text }));
    changeIssuer((d) => withValue(d, path, { paragraphs, draftedBy: by, draftedAt: at ?? new Date().toISOString(), acceptedBy: who, acceptedAt: new Date().toISOString() }));
    setWriting(draft?.writing, t.section);
    setLooking(false);
  };
  const edit = (text: Raw) => setWriting(draft?.writing, t.section, text.length ? text : [{ topic: "", text: "" }]);

  const shown = outdated ? again.data ?? drafted : drafted;
  return (
    <section className="nsec nt" aria-labelledby={`nt-${t.section}`}>
      <div className="nsec-hd"><h3 id={`nt-${t.section}`}>{t.title}</h3>
        {mine ? <Badge tone="green" dot>In your document</Badge> : <Badge tone="needs" dot>{newer ? "Read it and accept it" : "No text yet"}</Badge>}
      </div>
      {writing ? (
        <Editor text={writing} issuer={issuer} schema={schema} section={t.section} onChange={(x) => setWriting(draft?.writing, t.section, x)}
                onAccept={(x) => accept(x, drafted && !mine ? `${writer(drafted.generatedBy)}, then changed by hand` : "written by hand")} onDrop={() => setWriting(draft?.writing, t.section)} />
      ) : (
        <>
          {mine && (
            <>
              <p className="uf-hint">Accepted by {own.acceptedBy ?? "nobody named"}{own.acceptedAt ? ` on ${day(own.acceptedAt)}` : ""}. Its figures follow your data.</p>
              <Trouble problem={kept.problem} retry={kept.retry} what="The text could not be checked" />
              {kept.data && <TextView s={kept.data} schema={schema} issuer={issuer} />}
              <div className="btnrow">
                <Button size="sm" disabled={!kept.data} onClick={() => edit(plainOf(kept.data!))}>Edit</Button>
                <Confirm size="sm" label="Take it out of the document" question="The accepted text is removed." sure="Take it out" onConfirm={() => changeIssuer((d) => withValue(d, path, undefined))} />
                {newer && <button type="button" className="lk" aria-expanded={looking} onClick={() => setLooking(!looking)}>{looking ? "Hide the new draft" : "Look at the new draft"}</button>}
              </div>
            </>
          )}
          {shown && newer && (!mine || looking) && (
            <>
              {outdated && <p className="uf-hint">Your data has changed since this was drafted. The figures shown are today’s; draft it again if more than figures changed.</p>}
              <TextView s={{ ...shown, leftOut: drafted!.leftOut }} schema={schema} issuer={issuer} />
              <div className="btnrow">
                <Button variant="primary" size="sm" onClick={() => accept(rawOf(shown), writer(drafted!.generatedBy))}>{mine ? "Use this instead" : "Accept this text"}</Button>
                <Button size="sm" onClick={() => edit(plainOf(shown))}>Edit it first</Button>
              </div>
            </>
          )}
          {!mine && !newer && (
            <p className="fe-hollow">Have it drafted with the button above, or <button type="button" className="lk" onClick={() => edit([])}>write it yourself</button>.</p>
          )}
        </>
      )}
      {t.section === "risk-factors" && !!(issuer.business?.riskFactors?.length || issuer.riskFactors?.top10?.length) && (
        <p className="uf-hint">The {count((issuer.business?.riskFactors?.length ?? 0) || issuer.riskFactors.top10.length, "risk")} you recorded yourself {mine ? "are printed after this text" : "are printed in any case"}.</p>
      )}
    </section>
  );
}

/* ------------------------------------------------------------ reading a text */

/** A full stop behind a figure stays on its line: the figure is a button, and a line may break after those. */
const tailOf = (next?: Segment): string => (next?.kind === "plain" ? /^[.,;:)%’”]+/.exec(next.text)?.[0] ?? "" : "");

function TextView({ s, schema, issuer }: { s: NarrativeSection; schema: any; issuer: any }) {
  const [at, setAt] = useState<{ i: number; j: number; source: string } | null>(null);
  // Today's figure at that place: it changes while the field below it is filled in.
  const seg = at && s.paragraphs[at.i]?.segments[at.j], same = seg?.source === at?.source ? seg : null;
  return (
    <div className="nt-text">
      <p className={`auditbar ${s.audit.clean ? "clean" : "flag"}`}><span aria-hidden>{s.audit.clean ? "✓ " : "⚠ "}</span>{s.audit.verdict}</p>
      {s.paragraphs.map((p, i) => (
        <div key={i}>
          {p.topic && <h4 className="nt-topic">{p.topic}</h4>}
          <p className="npara">
            {p.segments.map((seg, j, all) => seg.kind === "plain" ? <React.Fragment key={j}>{j && all[j - 1].kind !== "plain" ? seg.text.slice(tailOf(seg).length) : seg.text}</React.Fragment>
              : <span key={j} className={seg.text.length < 40 ? "keep" : undefined}>
                  {seg.kind === "unsourced" ? <mark className="unsrc" title={UNSOURCED_HINT}>{seg.text}<span className="sr-only"> (not from your data)</span></mark>
                    : <button type="button" className="src" aria-expanded={at?.i === i && at.j === j} title={humanisePath(seg.source ?? "", issuer)}
                              onClick={() => setAt(at?.i === i && at.j === j ? null : { i, j, source: seg.source ?? "" })}>{seg.text}</button>}
                  {tailOf(all[j + 1])}
                </span>)}
          </p>
          {at?.i === i && same && <SourceOf key={`${at.i} ${at.j}`} seg={same} schema={schema} issuer={issuer} onClose={() => setAt(null)} />}
        </div>
      ))}
      {s.audit.findings.length > 0 && <Objections title={`${count(s.audit.findings.length, "figure is", "figures are")} not from your data`} items={s.audit.findings.map((f) => ({ text: f.context, why: "Enter it where it belongs, or take it out of the text." }))} />}
      {s.toConfirm.length > 0 && <Objections title={`${count(s.toConfirm.length, "sentence")} to look at`} items={s.toConfirm} />}
      {s.leftOut.length > 0 && <Objections title={`${count(s.leftOut.length, "sentence was", "sentences were")} left out`} items={s.leftOut} />}
    </div>
  );
}

function Objections({ title, items }: { title: string; items: { text: string; why: string }[] }) {
  return (
    <details className="nt-obj"><summary>{title}</summary>
      <ul>{items.map((x, i) => <li key={i}><q>{x.text}</q><span>{sentence(x.why)}</span></li>)}</ul>
    </details>
  );
}

/** Where a figure in the text comes from, and the field itself, to put it right. */
function SourceOf({ seg, schema, issuer, onClose }: { seg: Segment; schema: any; issuer: any; onClose: () => void }) {
  const [open, setOpen] = useState(false), source = seg.source ?? "", worked = source.startsWith("computed:");
  return (
    <div className="nt-src" role="group" aria-label={`Where ${seg.text} comes from`}>
      <p><b>{seg.text}</b> {humanisePath(source, issuer) || seg.label} {!worked && <From note={originOf(issuer, source)} />}</p>
      <p className="nt-srcact">
        {!worked && <button type="button" className="lk" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Close the field" : "Open the field"}</button>}
        <button type="button" className="lk" onClick={onClose}>Close</button>
      </p>
      {open && <InUnitOf text={seg.text}><AnswerHere schema={schema} paths={[source]} /></InUnitOf>}
    </div>
  );
}

/* ------------------------------------------------------------ writing a text */

function Editor({ text, issuer, schema, section, onChange, onAccept, onDrop }: {
  text: Raw; issuer: any; schema: any; section: string; onChange: (t: Raw) => void; onAccept: (t: Raw) => void; onDrop: () => void;
}) {
  const [asked, setAsked] = useState<Raw | null>(null);
  const got = useChecked(issuer, section, asked), some = text.some((p) => p.text?.trim());
  const now = useRef(text);
  React.useEffect(() => { now.current = text; });
  const set = (i: number, part: Partial<Paragraph>) => onChange(now.current.map((p, k) => (k === i ? { ...p, ...part } : p)));
  if (asked) return (
    <>
      <Trouble problem={got.problem} retry={got.retry} what="The text could not be checked" />
      {!got.data && got.loading && <p role="status" className="uf-hint">Checking every figure and claim against your data</p>}
      {got.data && <TextView s={got.data} schema={schema} issuer={issuer} />}
      <div className="btnrow">
        <Button variant="primary" size="sm" disabled={!got.data || got.loading} onClick={() => onAccept(rawOf(got.data!))}>{got.data && !got.data.audit.clean ? "Accept it as it is" : "Accept this text"}</Button>
        <Button size="sm" onClick={() => setAsked(null)}>Back to editing</Button>
      </div>
      {got.data && !got.data.audit.clean && <p className="uf-hint">What is marked above stays marked in the document as “Check before filing” until it is solved.</p>}
    </>
  );
  return (
    <div className="nt-edit">
      {text.map((p, i) => (
        <fieldset key={i} className="fe-year"><legend>Paragraph {i + 1}</legend>
          <PlainField label="What it is about" value={p.topic} take={(v) => set(i, { topic: v ?? "" })} />
          <PlainField label="Text" long value={p.text} take={(v) => set(i, { text: v ?? "" })} />
          {text.length > 1 && <button type="button" className="lk fe-remove" onClick={() => onChange(text.filter((_, k) => k !== i))} aria-label={`Remove paragraph ${i + 1}`}>Remove</button>}
        </fieldset>
      ))}
      <div className="btnrow">
        <Button size="sm" onClick={() => onChange([...text, { topic: "", text: "" }])}>Add a paragraph</Button>
        <span className="spacer" />
        <Confirm size="sm" label="Discard" question="Your changes to this text are lost." sure="Discard them" onConfirm={onDrop} />
        <Button variant="primary" size="sm" disabled={!some} onClick={() => setAsked(now.current.filter((p) => p.text?.trim()))}>Check it</Button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------- the test */

function Test({ result }: { result: NarrativeResult }) {
  const p = result.planted, caught = result.sections.flatMap((s) => s.leftOut.filter((x) => x.planted));
  return (
    <Notice tone={p && p.caught === p.count ? "green" : "red"} word="Test of the checks" action={<Button size="sm" onClick={closeTest}>Close</Button>}>
      {p ? `${p.count} false sentences were slipped into the text, as an AI might write them. ${p.caught === p.count ? "All of them were found and left out." : `${p.count - p.caught} got through.`}` : "The test gave no result."}
      {caught.length > 0 && <Objections title="See each of them, and why it was left out" items={caught} />}
    </Notice>
  );
}

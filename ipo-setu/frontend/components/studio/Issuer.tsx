"use client";
import React, { useId, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { startDraft } from "@/lib/draft";
import { FIELDS, SECTIONS, SHAPES } from "@/lib/fields";
import { count } from "@/lib/humanise";
import { said } from "@/lib/http";
import { kindOf, placeOf, wordsOf } from "@/lib/model";
import { useAnswer } from "@/lib/useAnswer";
import { OpenCopy, SaveCopy } from "../Copy";
import { Button, Confirm, Notice } from "../ui";
import { Fields, FormProvider, Group, PartAt } from "./form";
import { Fold, Step, StepProps, Trouble } from "./Step";
import { UnitSwitch } from "./unit";

/** What decides how everything else is asked and printed. */
const FIRST = ["identity.legalName", "identity.cin", "offer.platform", "offer.mechanism", "offer.components.freshIssue.amountMn", "offer.faceValue",
  "offer.designatedStockExchange", "identity.priorEntityType", "identity.conversionFromPriorEntityDate"];

/** The ways to begin. Whatever was there before is asked about first. */
export function Begin({ has }: { has?: string }) {
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const start = async (which: "blank" | "demo") => {
    setBusy(which); setProblem("");
    try { startDraft(await api[which]()); } catch (e) { setProblem(said(e)); setBusy(""); }
  };
  const question = `Your draft of ${has} in this browser will be replaced. Files you uploaded stay.`;
  return (
    <>
      {problem && <Notice tone="red" word="That did not work">{problem}</Notice>}
      {!has ? (
        <ul className="st-ways">
          <li><h3>From your papers</h3><p>Upload your accounts, registers and resolutions. Every figure, name and date in them is offered to you with the page it came from.</p>
            <Link className="btn btn-primary btn-md" href="/documents">Upload papers</Link></li>
          <li><h3>With an empty form</h3><p>Type what you know. What you leave open stays open: it is printed as [●] and becomes a question for whoever can answer it.</p>
            <Button loading={busy === "blank"} disabled={!!busy} onClick={() => start("blank")}>Start an empty form</Button></li>
          <li><h3>Look at a sample first</h3><p>Norspin International, from its public filing. Look around, change things, and start your own when you are ready.</p>
            <Button loading={busy === "demo"} disabled={!!busy} onClick={() => start("demo")}>Open the sample</Button></li>
          <li><h3>Go on with a saved draft</h3><p>From another computer, or from somebody who sent you theirs: the file that “Save a copy” made.</p>
            <OpenCopy size="md" /></li>
        </ul>
      ) : (
        <div className="btnrow">
          <Confirm size="sm" label="Start an empty form" question={question} sure="Replace my draft" loading={busy === "blank"} onConfirm={() => start("blank")} />
          <Confirm size="sm" label="Open the sample company" question={question} sure="Replace my draft" loading={busy === "demo"} onConfirm={() => start("demo")} />
        </div>
      )}
    </>
  );
}

export function IssuerStep({ issuer, schema, go }: StepProps & { schema: any }) {
  const [open, setOpen] = useState<string | null>(null);
  const work = useAnswer(issuer, api.worklist, 1500), name = issuer.identity?.legalName || "the company you began";
  const { asked, perSection } = useMemo(() => {
    const asked = new Set<string>(), perSection: Record<string, number> = {};
    for (const g of work.data?.groups ?? []) for (const t of g.tasks) for (const a of t.asks ?? []) {
      a.fields.forEach((f) => asked.add(f));
      const section = a.fields[0]?.split(/[.[]/)[0];
      if (section) perSection[section] = (perSection[section] ?? 0) + 1;
    }
    return { asked, perSection };
  }, [work.data]);

  return (
    <FormProvider value={{ schema, asked, toYears: () => go(2) }}>
      <Step at={0} title="Your company and the issue" onNext={() => go(1)} action={<UnitSwitch />}
            sub="Fill in what you know, in any order. It is kept in this browser as you type. What you leave open is printed as [●] and turns up in your worklist.">
        <Trouble problem={work.problem} retry={work.retry} what="Open questions cannot be shown" />
        <h3 className="st-h3">First things first</h3>
        <div className="fe-grid">{FIRST.map((p) => <PartAt key={p} path={p} />)}</div>

        <h3 className="st-h3">Everything about your company</h3>
        <Find schema={schema} />
        <div className="st-sections">
          {SECTIONS.map((s) => (
            <Fold key={s} open={open === s} onFlip={() => setOpen(open === s ? null : s)} head={wordsOf(s).label}
                  side={perSection[s] ? <span className="st-open">{count(perSection[s], "open question")}</span> : work.data ? <span className="st-none">Nothing open</span> : null}>
              <Group place={placeOf(schema, s)!} path={s} />
            </Fold>
          ))}
        </div>

        <h3 className="st-h3">This draft as a file</h3>
        <p className="st-note">Your draft is kept in this browser only. Save a copy to go on working on another computer, or to send it to your lead manager. The papers you uploaded are not part of the copy.</p>
        <div className="btnrow"><SaveCopy /><OpenCopy has={name} /></div>

        <h3 className="st-h3">Another company</h3>
        <Begin has={name} />
      </Step>
    </FormProvider>
  );
}

/** Every field of the form that can be opened by itself: not those inside a list, which has to have an entry first. */
const findable = (schema: any) => Object.keys(FIELDS).filter((k) => !/\[\]|\*/.test(k) && k.includes("."))
  .flatMap((k) => {
    const shape = Object.values(SHAPES).find((s) => k.startsWith(`${s}.`));
    return shape ? [] : [k];
  })
  .filter((k) => !FIELDS[k].elsewhere && placeOf(schema, k) && kindOf(placeOf(schema, k)!) !== undefined);

/** 450 fields in eleven parts: a word is quicker than a search through all of them. */
function Find({ schema }: { schema: any }) {
  const id = useId();
  const [text, setText] = useState(""), [at, setAt] = useState<string | null>(null);
  const all = useMemo(() => findable(schema), [schema]);
  const words = text.toLowerCase().split(/\s+/).filter((x) => x.length > 1);
  const inside = (k: string) => Object.keys(FIELDS).filter((x) => x.startsWith(`${k}.`) || x.startsWith(`${k}[`)).map((x) => FIELDS[x].label);
  const hits = !words.length ? [] : all.map((k) => {
    const own = `${FIELDS[k].label} ${FIELDS[k].one ?? ""}`.toLowerCase(), more = `${own} ${FIELDS[k].hint ?? ""} ${inside(k).join(" ")}`.toLowerCase();
    return { k, score: words.every((w) => own.includes(w)) ? 2 : words.every((w) => more.includes(w)) ? 1 : 0 };
  }).filter((h) => h.score).sort((a, b) => b.score - a.score || a.k.length - b.k.length).slice(0, 8);
  return (
    <div className="st-find" role="search">
      <label className="uf-label" htmlFor={id}>Find a field</label>
      <input id={id} type="search" className="ui-input" value={text} placeholder="e.g. employees, pledge, registrar" autoComplete="off" onChange={(e) => { setText(e.target.value); setAt(null); }} />
      <div aria-live="polite">
        {!!words.length && !hits.length && <p className="uf-hint">No field is called that. Try another word.</p>}
      </div>
      {hits.length > 0 && !at && (
        <ul>{hits.map(({ k }) => <li key={k}><button type="button" className="lk" onClick={() => setAt(k)}>{FIELDS[k].label}</button> <span>{FIELDS[k.split(".")[0]].label}</span></li>)}</ul>
      )}
      {at && <div className="st-found"><Fields paths={[at]} /><button type="button" className="lk" onClick={() => { setAt(null); setText(""); }}>Close</button></div>}
    </div>
  );
}

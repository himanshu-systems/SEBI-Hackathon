"use client";
/* Every check on the company's data. They are run when the step is opened and after an answer was given, never while
   somebody is typing one. */
import React, { useState } from "react";
import { api, Severity } from "@/lib/api";
import { useAnswer } from "@/lib/useAnswer";
import { RowsSkeleton, STAGES, Working } from "../Loading";
import { Button, Empty, Notice } from "../ui";
import { CATEGORY, categoriesOf, FindingRow, mostSerious, OPEN, SEVERITIES, SEVERITY } from "./Finding";
import { FormProvider } from "./form";
import { Step, StepProps, Trouble } from "./Step";
import { UnitSwitch } from "./unit";

export function ChecksStep({ issuer, schema, go }: StepProps & { schema: any }) {
  const [asOf, setAsOf] = useState(issuer);
  const [show, setShow] = useState<Severity | "open">("open");
  const [open, setOpen] = useState<string | null>(null);
  const checks = useAnswer(asOf, api.validate);
  const counts = checks.data?.summary.counts, todo = counts ? OPEN.reduce((n, s) => n + counts[s], 0) : 0;
  const old = asOf !== issuer && !open;

  const flip = (key: string) => { if (open) setAsOf(issuer); setOpen(open === key ? null : key); };
  const shown = (checks.data?.findings ?? []).map((f, i) => ({ f, key: `${f.rule_id} ${i}` }))
    .filter(({ f }) => (show === "open" ? OPEN.includes(f.severity) : f.severity === show));

  return (
    <FormProvider value={{ schema, toYears: () => go(2) }}>
      <Step at={4} title="Checks" onNext={() => go(5)} action={<UnitSwitch />}
            sub="Your data is held against the regulation, the exchange’s own criteria and itself. Each result names the rule it rests on, so you can read it and disagree.">
        <Trouble problem={checks.problem} retry={checks.retry} what="The checks did not run" />
        {!checks.data && checks.loading && <><Working stages={[...STAGES.validate]} /><RowsSkeleton n={6} /></>}
        {counts && (
          <>
            <p className={`st-verdict t-${counts.RED ? "red" : counts.NEEDS_INPUT ? "needs" : counts.AMBER ? "amber" : "green"}`} role="status">{checks.data!.summary.verdict}</p>
            {old && <Notice tone="amber" word="Your data has changed" action={<Button size="sm" loading={checks.loading} onClick={() => setAsOf(issuer)}>Check again</Button>}>These results are from before that.</Notice>}
            <div className="sh-seg st-seg" role="group" aria-label="Which results to show">
              <button type="button" aria-pressed={show === "open"} onClick={() => setShow("open")}>To do {todo}</button>
              {SEVERITIES.map((s) => <button key={s} type="button" aria-pressed={show === s} onClick={() => setShow(s)}>{SEVERITY[s].many} {counts[s]}</button>)}
            </div>
            {show !== "open" && <p className="uf-hint">{SEVERITY[show].means}</p>}
          </>
        )}
        <div aria-busy={checks.loading}>
          {categoriesOf(shown.map((x) => x.f)).map((c) => (
            <div key={c}>
              <h3 className="st-h3">{CATEGORY[c] ?? c} <span className="fe-count">{shown.filter((x) => x.f.category === c).length}</span></h3>
              {shown.filter((x) => x.f.category === c).sort((a, b) => mostSerious(a.f, b.f))
                .map(({ f, key }) => <FindingRow key={key} f={f} schema={schema} open={open === key} onFlip={() => flip(key)} />)}
            </div>
          ))}
        </div>
        {counts && !shown.length && <Empty title={show === "open" ? "Nothing left to do here" : "None of these"} body={show === "open" ? "Every check passed or needs nothing from you." : undefined} />}
      </Step>
    </FormProvider>
  );
}

"use client";
/* The figures: read from the accounts, checked against them, and open to correction year by year. */
import React, { useState } from "react";
import { changeIssuer, useIssuer } from "@/lib/draft";
import { FIELDS } from "@/lib/fields";
import { count } from "@/lib/humanise";
import { placeOf } from "@/lib/model";
import { originOf, withValue } from "@/lib/paths";
import { Compare } from "../files/Compare";
import { filesKey, useComparison, useLibrary } from "../files/hooks";
import { UploadBox, UploadQueue } from "../files/UploadBox";
import { Confirm, Notice } from "../ui";
import { FormProvider, From, Group } from "./form";
import { Fold, Step, StepProps } from "./Step";
import { UnitSwitch } from "./unit";
import { Years } from "./Years";

const ONLY = ["financials" as const];
const STATEMENTS = ["balanceSheet", "profitAndLoss", "cashFlow"];

export function FinancialsStep({ issuer, schema, go }: StepProps & { schema: any }) {
  const files = useLibrary(), cmp = useComparison(issuer, filesKey(files.docs), ONLY);
  const differ = cmp.data?.counts.differs ?? 0, fresh = cmp.data?.counts.missing ?? 0;
  const [open, setOpen] = useState<boolean | null>(null), shown = open ?? (differ + fresh > 0 && !cmp.other);
  return (
    <FormProvider value={{ schema }}>
      <Step at={2} title="Your accounts" onNext={() => go(3)} action={<UnitSwitch />}
            sub="The restated figures of the last three financial years, and of the part of this year that has been audited. Every figure of the document comes from here, and the ratios are worked out from it.">
        <UploadBox small category="doc.audited-financials" limitMb={files.status?.maxUploadMb} title="Upload the accounts" hint="PDF, scan, Excel or Word. The figures in them are offered to you below, each with its page." />
        <UploadQueue />
        {files.problem && <Notice tone="amber" word="Your files cannot be shown">{files.problem}</Notice>}
        {cmp.other && <Notice tone="amber" word="Another company">Your files are about {cmp.other.found}. This draft is about {cmp.other.draft}. Do not take their figures over by mistake.</Notice>}
        {cmp.data && (
          <Fold open={shown} onFlip={() => setOpen(!shown)} head="What your files say"
                side={differ ? `${count(differ, "figure differs", "figures differ")} from your draft` : fresh ? `${count(fresh, "figure")} not in your draft yet` : "Nothing new"}>
            <Compare issuer={issuer} data={cmp.data} loading={cmp.loading} problem={cmp.problem} onRetry={cmp.retry} onUse={(next) => changeIssuer(() => next)} />
          </Fold>
        )}
        <Years schema={schema} />
        <Statements />
        <Group place={placeOf(schema, "financials")!} path="financials" />
      </Step>
    </FormProvider>
  );
}

/** The statements line by line, as they were read from the accounts. They are printed as they are. */
function Statements() {
  const statements = useIssuer((d) => d?.financials?.statements), annexures = useIssuer((d) => d?.financials?.annexures), notes = useIssuer((d) => d?.meta?.fieldProvenance);
  const have = STATEMENTS.filter((k) => statements?.[k]?.rows?.length);
  if (!have.length && !annexures?.length) return null;
  return (
    <div className="fe-block">
      <p className="fe-title">In the document, line by line</p>
      <ul className="st-lines">
        {have.map((k) => {
          const path = `financials.statements.${k}`, label = FIELDS[path].label;
          return (
            <li key={k}><span>{label}, {count(statements[k].rows.length, "line")}</span> <From note={originOf({ meta: { fieldProvenance: notes } }, path)} />
              <Confirm size="sm" label="Remove" question={`The ${label.toLowerCase()} is taken out of the document.`} sure="Remove it" onConfirm={() => changeIssuer((d) => withValue(d, path, undefined))} />
            </li>
          );
        })}
        {!!annexures?.length && <li><span>{count(annexures.length, "note")} to the accounts</span></li>}
      </ul>
    </div>
  );
}

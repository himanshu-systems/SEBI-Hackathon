"use client";
/* The papers behind the document. One paper looks the same in the worklist and in the register: what it is for, how far
   it has come, and the file itself, uploaded right where it belongs. */
import React, { useState } from "react";
import { api, EvidenceItem, EvidenceStatus } from "@/lib/api";
import { useIssuer } from "@/lib/draft";
import { changePaper, PAPER_KINDS, PAPER_STATUS, paperOf } from "@/lib/evidence";
import { count } from "@/lib/humanise";
import { Doc } from "@/lib/library";
import { useAnswer } from "@/lib/useAnswer";
import { useLibrary } from "../files/hooks";
import { stateOf } from "../files/FileList";
import { UploadBox, UploadQueue } from "../files/UploadBox";
import { useViewer } from "../files/PageViewer";
import { Badge, Empty } from "../ui";
import { RowsSkeleton } from "../Loading";
import { PlainField } from "./boxes";
import { Fold, Step, StepProps, Trouble } from "./Step";

const NOTHING = {};
/** What is known about a paper right now, before the server has looked at it again. */
export function usePaper(it: EvidenceItem) {
  const record = useIssuer((d) => paperOf(d, it.id)) ?? NOTHING as ReturnType<typeof paperOf> & object;
  const status: EvidenceStatus = record.status ?? it.status;
  return { record, status, lacks: status !== "received" ? "" : it.udinRequired && !record.udin ? "UDIN missing" : !record.dateOfIssue ? "Date missing" : "" };
}

export function PaperStatus({ it }: { it: EvidenceItem }) {
  const { status, lacks } = usePaper(it), s = PAPER_STATUS.find((x) => x.status === status)!;
  const later = !it.dueNow && status === "not_started";
  return <>{lacks && <Badge tone="amber">{lacks}</Badge>}{later ? <Badge>Not needed yet</Badge> : <Badge tone={s.tone} dot>{s.label}</Badge>}</>;
}

export function PaperBody({ it, docs, limitMb }: { it: EvidenceItem; docs: Doc[] | null; limitMb?: number }) {
  const { record, status } = usePaper(it), view = useViewer();
  const own = docs?.filter((d) => d.category === it.id) ?? [];
  return (
    <div className="pp">
      <p className="pp-about">From <b>{it.partyLabel}</b>. {it.backs.length > 0 && <>Behind: {it.backs.join("; ")}. </>}{!it.dueNow && <>Needed later: {it.stageLabel}. </>}{it.note}</p>
      <p className="ui-cite"><span aria-hidden>§ </span>{it.citation}</p>
      <div className="sh-seg pp-seg" role="group" aria-label={`How far is it: ${it.title}`}>
        {PAPER_STATUS.map((s) => <button key={s.status} type="button" aria-pressed={s.status === status} onClick={() => changePaper(it.id, { status: s.status })}>{s.label}</button>)}
      </div>
      {status !== "not_applicable" && (
        <>
          <div className="pp-fields">
            <PlainField label="Date of issue" kind="date" value={record.dateOfIssue} take={(v) => changePaper(it.id, { dateOfIssue: v })} />
            {it.udinRequired && <PlainField label="UDIN" value={record.udin} hint="Printed on the certificate. Anyone can check it on the ICAI or ICSI website." take={(v) => changePaper(it.id, { udin: v })} />}
            <PlainField label="Where it is kept" value={record.reference} eg="Folder 4, or the file name" take={(v) => changePaper(it.id, { reference: v })} />
          </div>
          {own.length > 0 && (
            <ul className="pp-files">
              {own.map((d) => <li key={d.id}><button type="button" className="lk" disabled={!d.pages} onClick={() => view({ doc: d.id, name: d.name, page: 1, pages: d.pages })}>{d.name}</button> <span>{stateOf(d).word}</span></li>)}
            </ul>
          )}
          <UploadBox small category={it.id} limitMb={limitMb} title={own.length ? "Upload another file for this paper" : "Upload the paper"}
                     hint="It is marked as received, and what it says is offered on the page Documents." />
        </>
      )}
    </div>
  );
}

export function DocumentsStep({ issuer, go }: StepProps) {
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const papers = useAnswer(issuer, api.evidence, 800), files = useLibrary();
  const sum = papers.data?.summary, items = papers.data?.items.filter((i) => i.applicable) ?? [];
  return (
    <Step at={3} title="The papers behind the document" onNext={() => go(4)}
          sub="Every figure and statement needs something behind it: a certificate, a consent, a signed agreement, or a paper you already have. Exchanges mostly send a draft back for statements that have nothing.">
      <Trouble problem={papers.problem} retry={papers.retry} what="The list cannot be shown" />
      <UploadQueue />
      {!papers.data && papers.loading && <RowsSkeleton n={6} sev={false} />}
      {sum && (
        <>
          <p className="st-count" role="status"><b>{sum.received} of {sum.dueNow}</b> papers needed for the draft are here. {sum.requested > 0 && `${count(sum.requested, "more is", "more are")} on the way. `}{sum.later > 0 && `${sum.later} are needed only later, for the red herring prospectus.`}</p>
          <progress className="uq-bar" max={sum.dueNow || 1} value={sum.received} aria-label="Papers received" />
          <div className="sh-seg st-seg" role="group" aria-label="Which papers to show">
            <button type="button" aria-pressed={!all} onClick={() => setAll(false)}>Still missing</button>
            <button type="button" aria-pressed={all} onClick={() => setAll(true)}>All {items.length}</button>
          </div>
        </>
      )}
      {PAPER_KINDS.map(({ kind, label }) => {
        // One that was just marked stays where it is as long as it is open.
        const own = items.filter((i) => i.kind === kind && (all || i.status !== "received" || i.id === open)).sort((a, b) => +b.dueNow - +a.dueNow);
        if (!own.length) return null;
        return (
          <div key={kind}>
            <h3 className="st-h3">{label} <span className="fe-count">{own.length}</span></h3>
            {own.map((it) => (
              <Fold key={it.id} open={open === it.id} onFlip={() => setOpen(open === it.id ? null : it.id)} head={it.title} side={<PaperStatus it={it} />}>
                <PaperBody it={it} docs={files.docs} limitMb={files.status?.maxUploadMb} />
              </Fold>
            ))}
          </div>
        );
      })}
      {papers.data && !all && !items.some((i) => i.status !== "received") && <Empty title="Every paper is here" body="Choose “All” to look at them again." />}
    </Step>
  );
}

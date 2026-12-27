"use client";
/* Everything still missing, turned to face the person who has it. A task is done right here: the question with its
   fields, or the paper with its upload. The list is made anew when a task is closed, never while somebody is typing. */
import React, { useEffect, useMemo, useRef, useState } from "react";
import { api, WorkTask } from "@/lib/api";
import { count } from "@/lib/humanise";
import { useAnswer } from "@/lib/useAnswer";
import { useLibrary } from "../files/hooks";
import { UploadQueue } from "../files/UploadBox";
import { RowsSkeleton } from "../Loading";
import { Badge, Empty } from "../ui";
import { AnswerHere } from "./Answers";
import { FormProvider } from "./form";
import { PaperBody, PaperStatus } from "./Papers";
import { Fold, Step, StepProps, Trouble } from "./Step";
import { UnitSwitch } from "./unit";

type Kind = WorkTask["kind"];
const KINDS: { kind: Kind; label: string; word: string }[] = [
  { kind: "collect", label: "Papers to fetch", word: "Fetch" }, { kind: "provide", label: "Details to enter", word: "Enter" }, { kind: "write", label: "Texts to write", word: "Write" },
];

export function WorklistStep({ issuer, schema, go }: StepProps & { schema: any }) {
  const [asOf, setAsOf] = useState(issuer);
  const [open, setOpen] = useState<string | null>(null);
  const [kind, setKind] = useState<Kind | "all">("all");
  const [team, setTeam] = useState(false);
  const work = useAnswer(asOf, api.worklist), papers = useAnswer(asOf, api.evidence), files = useLibrary();
  const paper = useMemo(() => new Map(papers.data?.items.map((i) => [i.id, i])), [papers.data]);

  // Another company was opened in another tab: nothing on this list is about it.
  const company = issuer.identity?.cin ?? issuer.identity?.legalName;
  const was = useRef(company);
  useEffect(() => { if (was.current !== company && !open) { was.current = company; setAsOf(issuer); } }, [company, issuer, open]);

  const flip = (id: string) => { if (open) setAsOf(issuer); setOpen(open === id ? null : id); };
  const s = work.data?.summary;
  const groups = (work.data?.groups ?? []).filter((g) => !team || g.internal)
    .map((g) => ({ ...g, tasks: g.tasks.filter((t) => kind === "all" || t.kind === kind) })).filter((g) => g.tasks.length);

  return (
    <FormProvider value={{ schema, toYears: () => go(2) }}>
      <Step at={1} title="Your worklist" onNext={() => go(2)} action={<UnitSwitch />}
            sub="Everything the draft still needs, sorted by who has it. Most of it already exists as a paper somewhere. The list can grow as you answer: once your accounts are in, more precise questions can be asked.">
        <Trouble problem={work.problem} retry={work.retry} what="The list cannot be made" />
        <UploadQueue />
        {!work.data && work.loading && <RowsSkeleton n={8} sev={false} />}
        {s && (
          <>
            <p className="st-count" role="status"><b>{count(s.total, "thing")}</b> to do, {s.yourTeam} of them in your own company. {count(s.done, "paper is", "papers are")} here already.</p>
            <div className="st-filters">
              <div className="sh-seg" role="group" aria-label="What kind of task">
                <button type="button" aria-pressed={kind === "all"} onClick={() => setKind("all")}>All {s.total}</button>
                {KINDS.map((k) => <button key={k.kind} type="button" aria-pressed={kind === k.kind} onClick={() => setKind(k.kind)}>{k.label} {s[k.kind]}</button>)}
              </div>
              <div className="sh-seg" role="group" aria-label="Whose tasks">
                <button type="button" aria-pressed={!team} onClick={() => setTeam(false)}>Everyone</button>
                <button type="button" aria-pressed={team} onClick={() => setTeam(true)}>Only your company</button>
              </div>
            </div>
          </>
        )}
        {groups.map((g) => (
          <div key={g.owner}>
            <h3 className="st-h3">{g.label} <span className="fe-count">{g.tasks.length}</span></h3>
            {g.tasks.map((t) => (
              <Fold key={t.id} open={open === t.id} onFlip={() => flip(t.id)} head={t.title}
                    side={t.evidenceId && paper.has(t.evidenceId) ? <PaperStatus it={paper.get(t.evidenceId)!} /> : <Badge>{KINDS.find((k) => k.kind === t.kind)?.word}</Badge>}>
                <Task t={t} schema={schema} paper={t.evidenceId ? paper.get(t.evidenceId) : undefined} files={files} />
              </Fold>
            ))}
          </div>
        ))}
        {s && !groups.length && <Empty title={s.total ? "Nothing of this kind" : "Nothing left to do for the draft"} body={s.total ? "Choose another kind above." : "What remains falls due later, with the red herring prospectus."} />}
      </Step>
    </FormProvider>
  );
}

function Task({ t, schema, paper, files }: { t: WorkTask; schema: any; paper?: Parameters<typeof PaperBody>[0]["it"]; files: ReturnType<typeof useLibrary> }) {
  if (t.kind === "collect") return paper ? <PaperBody it={paper} docs={files.docs} limitMb={files.status?.maxUploadMb} /> : <p className="uf-hint">{t.how}</p>;
  return (
    <>
      <p className="pp-about">You find this in: {t.source}.</p>
      {(t.asks ?? []).map((a) => (
        <div className="ask" key={a.message}>
          <p className="ask-say">{a.message}</p>
          <AnswerHere schema={schema} paths={a.fields} />
        </div>
      ))}
    </>
  );
}

"use client";
import { useEffect, useState } from "react";
import { AiStatus, api } from "@/lib/api";
import { changeDraft, useDraft } from "@/lib/draft";
import { said } from "@/lib/http";
import { loadSchema } from "@/lib/model";
import { AppShell } from "@/components/AppShell";
import { SaveCopy } from "@/components/Copy";
import { FirstRun, ReplayExplainers } from "@/components/Explain";
import { ViewerHost } from "@/components/files/PageViewer";
import { SheetSkeleton } from "@/components/Loading";
import { Button, Card, Notice } from "@/components/ui";
import { ChecksStep } from "@/components/studio/Checks";
import { FinancialsStep } from "@/components/studio/Financials";
import { GenerateStep } from "@/components/studio/Generate";
import { STEP_HELP } from "@/components/studio/help";
import { Begin, IssuerStep } from "@/components/studio/Issuer";
import { NarrativeStep } from "@/components/studio/Narrative";
import { DocumentsStep } from "@/components/studio/Papers";
import { ReviewStep } from "@/components/studio/Review";
import { STEPS } from "@/components/studio/Step";
import { WorklistStep } from "@/components/studio/Worklist";

/* The eight steps from an empty form to a signed-off document. The draft is kept in this browser as it is typed
   (lib/draft), so a step switch, a reload or a closed tab never costs anybody their answers. */

export default function StudioPage() {
  return <ViewerHost><Studio /></ViewerHost>;
}

function Studio() {
  const draft = useDraft();
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [schema, setSchema] = useState<any>(null);
  const [problem, setProblem] = useState("");
  const load = () => { setProblem(""); loadSchema().then(setSchema, (e) => setProblem(said(e))); };
  useEffect(load, []);
  useEffect(() => { api.aiStatus().then(setAi, () => {}); }, []);

  // Nothing is shown before the browser's storage has been read: the start screen would flash and vanish.
  if (!draft) return <AppShell current="/studio" mainId="studio-main" crumb="The studio"><h1 className="sr-only">The studio</h1></AppShell>;

  const issuer = draft.issuer, step = issuer ? Math.min(Math.max(draft.step ?? 0, 0), STEPS.length - 1) : 0;
  const done = new Set(draft.done ?? []);
  const mark = (n: number) => { if (!done.has(n)) changeDraft({ done: [...done, n].sort() }); };
  const go = (n: number) => {
    changeDraft({ step: n, ...(n === step + 1 && step !== 6 ? { done: [...new Set([...done, step])].sort() } : {}) });
    window.scrollTo({ top: 0 });
  };
  const at = { issuer, ai, go };

  return (
    <AppShell
      current="/studio" mainId="studio-main"
      crumb={<>{issuer?.identity?.legalName || "The studio"}, <b>step {step + 1} of {STEPS.length}</b></>}
      badge={ai && <span className={`badge ${ai.live ? "live" : "mock"}`}>{ai.live ? `AI: ${ai.model}` : "No AI connected"}</span>}
      topbarExtra={
        <div className="sh-progress" role="progressbar" aria-valuemin={0} aria-valuemax={STEPS.length} aria-valuenow={done.size} aria-label={`${done.size} of ${STEPS.length} steps done`}>
          <div className="sh-progressfill" style={{ width: `${(done.size / STEPS.length) * 100}%` }} />
        </div>
      }>
      <h1 className="sr-only">Offer document studio, step {step + 1} of {STEPS.length}: {STEPS[step]}</h1>
      {issuer && (
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s}>
              <button type="button" aria-current={step === i ? "step" : undefined} className={`step${step === i ? " active" : ""}${done.has(i) ? " done" : ""}`} onClick={() => go(i)}>
                <span className="n" aria-hidden>{done.has(i) ? "✓" : i + 1}</span>{s}{done.has(i) && <span className="sr-only"> (done)</span>}
              </button>
            </li>
          ))}
        </ol>
      )}
      <FirstRun key={step} id={`studio-step-${step}`} title={STEP_HELP[step].title} next={issuer ? STEP_HELP[step].next : "Choose how you want to begin."}>{STEP_HELP[step].body}</FirstRun>
      {problem && <Notice tone="red" word="The studio cannot be opened" action={<Button size="sm" onClick={load}>Try again</Button>}>{problem} Your draft is safe in this browser.</Notice>}

      {!issuer ? <Card title="How do you want to begin?" subtitle="You can change your mind later. Whatever you enter is kept in this browser."><Begin /></Card>
        : !schema ? !problem && <SheetSkeleton />
        : step === 0 ? <IssuerStep {...at} schema={schema} />
        : step === 1 ? <WorklistStep {...at} schema={schema} />
        : step === 2 ? <FinancialsStep {...at} schema={schema} />
        : step === 3 ? <DocumentsStep {...at} />
        : step === 4 ? <ChecksStep {...at} schema={schema} />
        : step === 5 ? <NarrativeStep {...at} schema={schema} />
        : step === 6 ? <GenerateStep {...at} onDone={() => mark(6)} />
        : <ReviewStep {...at} onCertified={() => mark(7)} />}

      <div className="studio-foot">{issuer && step > 0 && <SaveCopy variant="ghost" />}<ReplayExplainers ids={STEPS.map((_, i) => `studio-step-${i}`)} /></div>
    </AppShell>
  );
}

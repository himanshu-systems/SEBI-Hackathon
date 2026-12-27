"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api, EvidenceResult } from "@/lib/api";
import { changeDraft, isEmptyCompany, readDraft, startDraft } from "@/lib/draft";
import { count } from "@/lib/humanise";
import { eraseWorkspace, said } from "@/lib/http";
import { isClear, library } from "@/lib/library";
import { AppShell } from "@/components/AppShell";
import { FirstRun } from "@/components/Explain";
import { Badge, Button, Card, Confirm, Empty, Notice } from "@/components/ui";
import { RowsSkeleton } from "@/components/Loading";
import { UploadBox, UploadQueue } from "@/components/files/UploadBox";
import { FileFacts, FileList } from "@/components/files/FileList";
import { Compare, Used } from "@/components/files/Compare";
import { ViewerHost } from "@/components/files/PageViewer";
import { filesKey, useComparison, useLibrary } from "@/components/files/hooks";
import "./documents.css";

/* The company's papers. They are read on the server as soon as they arrive, every kind of value in every
   file, so nobody has to say what a file is. Nothing goes into the draft before a person takes it over. */

export default function DocumentsPage() {
  return <ViewerHost><Documents /></ViewerHost>;
}

function Documents() {
  const files = useLibrary();
  /** `own` is false when there is no draft yet and an empty form stands in for it. */
  const [draft, setDraft] = useState<{ issuer: any; own: boolean } | null>(null);
  const [before, setBefore] = useState<any>(null);
  const [evidence, setEvidence] = useState<EvidenceResult | null>(null);
  const [aiLive, setAiLive] = useState(false);
  const [chosen, setChosen] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setProblem("");
    try {
      const { issuer } = await readDraft();
      setDraft(issuer ? { issuer, own: true } : { issuer: await api.blank(), own: false });
    } catch (e) { setProblem(said(e)); }
  }, []);
  useEffect(() => { void load(); api.aiStatus().then((a) => setAiLive(a.live), () => {}); }, [load]);
  useEffect(() => {
    if (!draft?.own) return;
    let live = true;
    api.evidence(draft.issuer).then((e) => { if (live) setEvidence(e); }, () => {});
    return () => { live = false; };
  }, [draft]);

  const cmp = useComparison(draft?.issuer, filesKey(files.docs));
  const docs = files.docs;
  const open = docs?.find((d) => d.id === chosen) ?? docs?.[0];
  const name = draft?.own ? draft.issuer?.identity?.legalName : "";
  const other = draft?.own ? cmp.other : null;

  const keep = (issuer: any) => { changeDraft({ issuer }); setDraft({ issuer, own: true }); };
  const take = (issuer: any, _changed: Used) => { setBefore(draft!.issuer); setMessage(""); keep(issuer); };

  /** A new draft from what the files say. What needs a second look stays out and is offered below afterwards. */
  const begin = async () => {
    setBusy(true); setProblem("");
    try {
      const empty = await api.blank();
      const ids = (await library.compare(empty)).rows.filter((r) => r.status === "missing" && isClear(r)).map((r) => r.id);
      const issuer = ids.length ? (await library.use(empty, ids)).issuer : empty;
      startDraft(issuer);
      setBefore(null);
      setDraft({ issuer, own: true });
      setMessage(`Your draft has begun with ${count(ids.length, "value")} from your files. Each remembers the page it came from.`);
    } catch (e) { setProblem(said(e)); }
    finally { setBusy(false); }
  };

  const erase = async () => {
    setProblem("");
    try { await eraseWorkspace(); setMessage("Everything the server kept for you has been erased."); }
    catch (e) { setProblem(said(e)); }
    void files.refresh();
  };

  const found = cmp.data?.counts.missing ?? 0;
  const readyToBegin = !!draft && (!draft.own || isEmptyCompany(draft.issuer)) && found > 0;

  return (
    <AppShell current="/documents" mainId="documents-main"
              crumb={<b>{draft ? name || "No draft yet" : "Documents"}</b>}
              badge={docs?.length ? <Badge>{count(docs.length, "file")}</Badge> : undefined}>
      <FirstRun id="documents-intro" title="Start with the papers you already have"
                next="Drop in your audited accounts, or a folder of files. It does not matter in which order.">
        <p>Every figure, name and date in them is offered for your draft together with the page it came from. You decide what goes in.</p>
        <p>No paper for something? Do not make up a figure. Type what you know in the studio’s{" "}
          <Link href="/studio" onClick={() => { if (draft?.own) changeDraft({ step: 1 }); }}>worklist</Link>, and it stays marked as yours to prove.</p>
      </FirstRun>

      <div className="sh-head">
        <div>
          <h1>Documents</h1>
          <p>Upload your papers and see what they say next to your draft. Nothing goes into the draft until you take it over.</p>
        </div>
      </div>

      {files.status?.warning && <Notice tone="amber" word="Keep your own copies">{files.status.warning}</Notice>}
      {files.lost && (
        <Notice tone="amber" word="Your files are gone from the server" action={<Button size="sm" onClick={files.lossSeen}>I understand</Button>}>
          The server no longer has the files you uploaded earlier. That happens after {files.status?.keptDays ? `${files.status.keptDays} days` : "a long time"} without a visit, or when the server was set up anew. Your draft is safe in this browser; upload the files again to check it against them.
        </Notice>
      )}
      {files.problem && <Notice tone="red" word="Your files cannot be shown" action={<Button size="sm" onClick={files.refresh}>Try again</Button>}>{files.problem}</Notice>}
      {problem && <Notice tone="red" word="That did not work" action={!draft ? <Button size="sm" onClick={load}>Try again</Button> : undefined}>{problem}</Notice>}
      <div aria-live="polite">{message && <Notice tone="green" word="Done">{message}</Notice>}</div>

      <div className="dc">
        <div className="dc-left">
          <UploadBox limitMb={files.status?.maxUploadMb} />
          <UploadQueue />
          <Card title="Your files" pad={false}>
            {!docs && !files.problem && <div className="dc-pad"><RowsSkeleton n={3} sev={false} /></div>}
            {docs && !docs.length && <Empty title="No files yet" body="Good ones to start with: audited accounts, the MOA and AOA, the share register, board resolutions." />}
            {!!docs?.length && <FileList docs={docs} chosen={open?.id ?? null} onChoose={setChosen} />}
          </Card>
        </div>
        <div className="dc-right">
          <Card title={open ? open.name : "What was read"} className="dc-file">
            {open
              ? <FileFacts key={open.id} doc={open} aiLive={aiLive} onRemove={files.remove} onChange={() => { void files.refresh(); cmp.retry(); }} />
              : <Empty title="Nothing to show yet" body="Choose a file to see what was read from it, page by page." />}
          </Card>
        </div>
      </div>

      {!!docs?.length && draft && (
        <Card className="dc-compare"
              title={draft.own ? "What your files say, next to your draft" : "What your files say"}
              subtitle={draft.own ? "A merchant banker checks every figure of the offer document against its source. These are the same checks."
                                  : "You have no draft yet. Begin one with these values, and add the rest as you go."}
              action={readyToBegin
                ? <Button variant="primary" loading={busy} onClick={begin}>Start my draft from these files</Button>
                : before && <Button size="sm" onClick={() => { keep(before); setBefore(null); }}>Undo</Button>}>
          {other && (
            <Notice tone="amber" word="Another company" action={
              <Confirm size="sm" label="Start a new draft from these files" sure={`Replace the draft of ${other.draft}`} loading={busy}
                       question={`The draft of ${other.draft} in this browser will be replaced.`} onConfirm={begin} />}>
              Your files are about {other.found}. Your draft is about {other.draft}.
            </Notice>
          )}
          {!docs.some((d) => d.state === "ready")
            ? <Empty title="Your files are still being read" body="What they say appears here as soon as the first one is done." />
            : <Compare issuer={draft.issuer} data={cmp.data} loading={cmp.loading} problem={cmp.problem} onRetry={cmp.retry} onUse={take} fresh={!draft.own} />}
        </Card>
      )}

      {evidence && draft?.own && (
        <Card className="dc-compare" title="Papers the filing needs"
              subtitle={`${evidence.summary.received} of the ${evidence.summary.dueNow} papers due at this stage are marked as received.`}
              action={<Link className="btn btn-secondary btn-sm" href="/studio" onClick={() => changeDraft({ step: 3 })}>See what is missing</Link>}>
          <progress className="uq-bar" max={evidence.summary.dueNow || 1} value={evidence.summary.received} aria-label="Papers received" />
          <p className="dc-note">Uploading a file here does not mark a paper as received. You do that in the studio, for the paper it is.</p>
        </Card>
      )}

      {!!docs?.length && (
        <p className="dc-erase">
          <Confirm label="Erase all my files from the server" sure="Erase everything" variant="ghost" size="sm"
                   question="All your files, what was read from them and your review are erased from the server. Your draft in this browser stays." onConfirm={erase} />
        </p>
      )}
    </AppShell>
  );
}

"use client";
/* The files on the server: how far each has been read, and what was read from it. */
import React, { useEffect, useState } from "react";
import { download } from "@/lib/api";
import { said } from "@/lib/http";
import { Doc, FACT_KINDS, Fact, FactKind, FactReport, library } from "@/lib/library";
import { bytes, count, sentence } from "@/lib/humanise";
import { Badge, Button, Confirm, Skeleton, Tone } from "../ui";
import { useViewer } from "./PageViewer";
import "./files.css";

export function stateOf(d: Doc): { word: string; tone: Tone; busy?: boolean } {
  if (d.state === "failed") return { word: "Could not be read", tone: "red" };
  if (d.state === "queued") return { word: "Waiting to be read", tone: "neutral", busy: true };
  if (d.state === "reading") return { word: d.pages ? `Reading page ${Math.min(d.read + 1, d.pages).toLocaleString("en-IN")} of ${d.pages.toLocaleString("en-IN")}` : "Reading", tone: "accent", busy: true };
  if (d.state === "indexing") return { word: "Making it searchable", tone: "accent", busy: true };
  if (d.facts === null) return { word: "Looking for figures and names", tone: "accent", busy: true };
  if (d.unread) return { word: `Read, except ${count(d.unread, "page")}`, tone: "amber" };
  return { word: "Read", tone: "green" };
}

const total = (d: Doc) => Object.values(d.facts ?? {}).reduce((a, b) => a + (b ?? 0), 0);

export function FileList({ docs, chosen, onChoose }: { docs: Doc[]; chosen: string | null; onChoose: (id: string) => void }) {
  return (
    <ul className="fl">
      {docs.map((d) => {
        const s = stateOf(d);
        return (
          <li key={d.id}>
            <button type="button" className={`fl-row${chosen === d.id ? " is-open" : ""}`} aria-pressed={chosen === d.id} onClick={() => onChoose(d.id)}>
              <span className="fl-name">{d.name}</span>
              <Badge tone={s.tone}>{s.word}</Badge>
              <span className="fl-meta">
                {[bytes(d.bytes), d.pages ? count(d.pages, "page") : "", d.facts ? `${count(total(d), "value")} found` : ""].filter(Boolean).join(", ")}
              </span>
              {d.state === "reading" && d.pages ? <progress className="uq-bar" max={d.pages} value={d.read} aria-label={`Reading ${d.name}`} /> : null}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** What was read from one file, and what can be done with it. */
export function FileFacts({ doc, aiLive, onRemove, onChange }: { doc: Doc; aiLive: boolean; onRemove: (id: string) => Promise<void>; onChange: () => void }) {
  const open = useViewer();
  const [kinds, setKinds] = useState<Partial<Record<FactKind, FactReport>> | null>(null);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState("");
  const ready = doc.state === "ready" && doc.facts !== null;

  useEffect(() => {
    setKinds(null); setNote(""); setProblem("");
    if (!ready) return;
    const stop = new AbortController();
    library.facts(doc.id, stop.signal).then((r) => { setKinds(r.kinds); setNote(r.problem); },
      (e) => { if (!stop.signal.aborted) setProblem(said(e)); });
    return () => stop.abort();
  }, [doc.id, ready]);

  const run = async (what: string, job: () => Promise<void>) => {
    setBusy(what); setProblem("");
    try { await job(); } catch (e) { setProblem(said(e)); } finally { setBusy(""); }
  };
  const askAi = () => run("ai", async () => {
    const wanted = FACT_KINDS.map((k) => k.kind).filter((k) => kinds?.[k]?.facts.length || k === "financials" || k === "identity");
    const got = await library.factsByAi(doc.id, wanted);
    setKinds((now) => ({ ...now, ...got.kinds }));
    const all = Object.values(got.account);
    const found = all.reduce((n, a) => n + a.found, 0), dropped = all.reduce((n, a) => n + a.dropped.length, 0);
    const failed = all.find((a) => a.problem)?.problem;
    setNote([found ? `The AI found ${count(found, "more value")}. Each is marked, and none goes into your draft by itself.` : "The AI found nothing more in this file.",
      dropped ? `${count(dropped, "answer")} could not be found on the page and ${dropped === 1 ? "was" : "were"} dropped.` : "", failed ?? ""].filter(Boolean).join(" "));
    onChange();
  });
  const s = stateOf(doc);
  const shown = FACT_KINDS.filter((k) => kinds?.[k.kind]?.facts.length);

  return (
    <div className="ff">
      <div className="ff-act">
        {!!doc.read && <Button size="sm" onClick={() => open({ doc: doc.id, name: doc.name, page: 1, pages: doc.pages })}>Open it</Button>}
        <Button size="sm" loading={busy === "save"} onClick={() => run("save", async () => download(await library.original(doc.id), doc.name))}>Download</Button>
        {aiLive && ready && <Button size="sm" loading={busy === "ai"} onClick={askAi}>Ask the AI for what is missing</Button>}
        <Confirm size="sm" label="Delete" sure="Delete this file" question="It is erased from the server, with everything read from it. Values already in your draft stay."
                 onConfirm={() => run("remove", () => onRemove(doc.id))} />
      </div>
      <p className="ff-state">
        <Badge tone={s.tone}>{s.word}</Badge>
        {doc.state === "failed" && <span>{sentence(doc.error ?? "")}</span>}
      </p>
      {doc.problems.length > 0 && (
        <details className="ff-pages">
          <summary>{doc.unread ? `${count(doc.unread, "page")} could not be read` : `${count(doc.problems.length, "page")} to check by eye`}</summary>
          <ul>
            {doc.problems.map((p) => (
              <li key={p.page}><button type="button" className="lk" onClick={() => open({ doc: doc.id, name: doc.name, page: p.page, pages: doc.pages })}>{p.label}</button>: {sentence(p.problem)}</li>
            ))}
          </ul>
        </details>
      )}
      <div aria-live="polite">{note && <p className="ff-note">{note}</p>}</div>
      {problem && <p className="ff-fail" role="alert">{problem}</p>}
      {ready && !kinds && !problem && <Skeleton h={160} />}
      {kinds && !shown.length && !note && <p className="ff-note">No figures, names or dates for the offer document were found in this file. You can still search it and ask about it.</p>}
      {shown.map(({ kind, label }) => (
        <details key={kind} className="ff-kind" open={shown.length < 3}>
          <summary>{label} <span className="ff-n">{kinds![kind]!.facts.length}</span></summary>
          <Facts facts={kinds![kind]!.facts} onOpen={(f) => open({ doc: doc.id, name: doc.name, page: f.page, quote: f.quote, pages: doc.pages })} />
          {kinds![kind]!.checks.length > 0 && (
            <ul className="ff-checks">
              {kinds![kind]!.checks.map((c, i) => (
                <li key={i} className={c.ok ? "ok" : "no"}><b>{c.ok ? "Adds up" : "Look at this"}:</b> {c.check}{c.when ? `, ${c.when}` : ""}{c.detail ? ` (${c.detail})` : ""}</li>
              ))}
            </ul>
          )}
        </details>
      ))}
    </div>
  );
}

function Facts({ facts, onOpen }: { facts: Fact[]; onOpen: (f: Fact) => void }) {
  return (
    <ul className="ff-facts">
      {facts.map((f, i) => (
        <li key={i}>
          <span className="ff-label">{f.label}{f.when && <span className="ff-when">{f.when}</span>}</span>
          <span className="ff-value">
            {f.said}
            {f.how === "ai" && <Badge tone="amber">Read by AI</Badge>}
            {f.unsure && <Badge tone="amber">Unclear on the scan</Badge>}
            {f.problem && <span className="ff-why">{sentence(f.problem)}</span>}
          </span>
          <button type="button" className="lk" onClick={() => onOpen(f)} aria-label={`${f.label}${f.when ? `, ${f.when}` : ""}: see page ${f.page}`}>page {f.page}</button>
        </li>
      ))}
    </ul>
  );
}

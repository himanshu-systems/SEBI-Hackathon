"use client";
/* The draft next to the company's own papers. A merchant banker does this by hand for every figure:
   does it match a page, does it differ from one, or is there no paper behind it? */
import React, { useEffect, useMemo, useRef, useState } from "react";
import { said } from "@/lib/http";
import { Comparison, CompareRow, FACT_KINDS, Place, RowStatus, isClear, library } from "@/lib/library";
import { count, sentence } from "@/lib/humanise";
import { Badge, Blank, Button, Empty, Notice, Tone } from "../ui";
import { RowsSkeleton } from "../Loading";
import { useViewer } from "./PageViewer";
import "./files.css";

const WORDS: Record<RowStatus, { word: string; tone: Tone; filter: string; none: string }> = {
  differs: { word: "Differs", tone: "amber", filter: "Differ", none: "No value in your draft differs from your files." },
  missing: { word: "Not in your draft", tone: "accent", filter: "Not in your draft", none: "Your draft has everything your files say." },
  nosource: { word: "No file behind it", tone: "neutral", filter: "No file behind it", none: "Every value in your draft was found in a file." },
  matches: { word: "Agrees", tone: "green", filter: "Agree", none: "No value in your draft matches a file yet." },
};
const ORDER: RowStatus[] = ["differs", "missing", "nosource", "matches"];

export type Used = { id: string; path: string; label: string; value: string }[];

export function Compare({ issuer, data, loading, problem, onRetry, onUse, fresh }: {
  issuer: any; data: Comparison | null; loading: boolean; problem: string; onRetry: () => void;
  /** Gets the draft with the values taken over. The caller keeps it. */
  onUse: (issuer: any, changed: Used) => void;
  /** There is no draft yet, so there is only one side to show. */
  fresh?: boolean;
}) {
  const [picked, setPicked] = useState<RowStatus | null>(null);
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState("");
  const [message, setMessage] = useState("");
  const now = useRef(issuer);
  useEffect(() => { now.current = issuer; }, [issuer]);
  const show: RowStatus = fresh ? "missing" : picked && data?.counts[picked] !== undefined ? picked
    : ORDER.find((s) => data?.counts[s]) ?? "matches";
  const rows = useMemo(() => (data?.rows ?? []).filter((r) => r.status === show), [data, show]);
  const clear = show === "missing" ? rows.filter(isClear) : [];

  if (problem && !data) return <Notice tone="red" word="Not compared" action={<Button size="sm" onClick={onRetry}>Try again</Button>}>{problem}</Notice>;
  if (!data) return <RowsSkeleton n={5} sev={false} />;
  if (!data.rows.length) return <Empty title="Nothing for the offer document was found in these files"
    body="You can still search them and ask about them. Audited accounts, the MOA and AOA, the share register and board resolutions hold the most." />;

  const use = async (key: string, ids: string[], choice?: Record<string, number>) => {
    setBusy(key); setFailed(""); setMessage("");
    try {
      // Something typed while the server was working must not be lost: then it is asked again, with that in it.
      let sent = now.current, got = await library.use(sent, ids, choice);
      for (let i = 0; i < 3 && sent !== now.current; i++) { sent = now.current; got = await library.use(sent, ids, choice); }
      onUse(got.issuer, got.changed);
      const left = ids.length - got.changed.length;
      setMessage(`${got.changed.length === 1 ? `${got.changed[0].label} is` : `${count(got.changed.length, "value")} are`} now in your draft, with the page ${got.changed.length === 1 ? "it" : "each"} came from.${
        left > 0 ? ` ${count(left, "value")} could not be taken over, because the files have changed.` : ""}`);
    } catch (e) { setFailed(said(e)); }
    finally { setBusy(""); }
  };

  return (
    <div className={`cf${fresh ? " is-fresh" : ""}`} aria-busy={loading}>
      {!fresh && (
        <div className="cf-bar">
          <div className="sh-seg" role="group" aria-label="Which values to show">
            {ORDER.map((s) => (
              <button key={s} type="button" aria-pressed={show === s} onClick={() => { setPicked(s); setMessage(""); }}>{WORDS[s].filter} {data.counts[s]}</button>
            ))}
          </div>
          {clear.length > 1 && (
            <Button size="sm" variant="primary" loading={busy === "all"} disabled={!!busy} onClick={() => use("all", clear.map((r) => r.id))}>
              Add {clear.length === rows.length ? `all ${clear.length}` : `the ${clear.length} clear ones`} to my draft
            </Button>
          )}
        </div>
      )}
      {!fresh && clear.length > 1 && clear.length < rows.length && (
        <p className="cf-hint">{count(rows.length - clear.length, "value")} {rows.length - clear.length === 1 ? "is" : "are"} left for you to look at: read by an AI, unclear on the scan, or different in two files.</p>
      )}
      <div aria-live="polite">{message && <p className="cf-done">{message}</p>}</div>
      {(failed || problem) && <Notice tone="red" word="That did not work" action={problem ? <Button size="sm" onClick={onRetry}>Try again</Button> : undefined}>{failed || problem}</Notice>}
      {!rows.length && <p className="cf-none">{WORDS[show].none}</p>}
      {FACT_KINDS.filter(({ kind }) => rows.some((r) => r.kind === kind)).map(({ kind, label }, i) => {
        const of = rows.filter((r) => r.kind === kind);
        return (
          // Long lists start folded, but never one that has to be looked at.
          <details key={`${show} ${kind}`} className="cf-group" open={show === "differs" || rows.length <= 15 || i === 0}>
            <summary><h3>{label}</h3> <span className="ff-n">{of.length}</span></summary>
            <ul>{of.map((r) => <Row key={r.id} row={r} fresh={fresh} busy={busy} onUse={(n) => use(r.id, [r.id], n === undefined ? undefined : { [r.id]: n })} />)}</ul>
          </details>
        );
      })}
    </div>
  );
}

function Row({ row: r, fresh, busy, onUse }: { row: CompareRow; fresh?: boolean; busy: string; onUse: (other?: number) => void }) {
  const w = WORDS[r.status];
  const usable = r.status === "differs" || r.status === "missing" || !!r.adds?.length || !!r.others?.length;
  return (
    <li className="cf-row">
      <div className="cf-what">
        <span className="cf-label">{r.label}</span>
        {r.when && <span className="cf-when">{r.when}</span>}
        {!fresh && <Badge tone={w.tone}>{w.word}</Badge>}
      </div>
      <dl className="cf-values">
        {!fresh && (
          <div>
            <dt>Your draft</dt>
            <dd>{r.draft ?? <Blank field={r.label} />}{!!r.backedBy?.length && r.status !== "matches" && <Pages places={r.backedBy} word="taken from" />}</dd>
          </div>
        )}
        <div>
          <dt>Your files</dt>
          <dd>
            {r.found ?? <span className="cf-nothing">Nothing found</span>}
            {r.ai && <Badge tone="amber">Read by AI</Badge>}
            {r.unsure && <Badge tone="amber">Unclear on the scan</Badge>}
            {!!r.places?.length && <Pages places={r.places} />}
            {r.problem && <span className="cf-why">{sentence(r.problem)}</span>}
            {!!r.parts?.length && <ul className="cf-parts">{r.parts.map((p) => <li key={p.what}>{p.what}: {p.draft || "nothing"} in your draft, {p.found || "nothing"} in the file</li>)}</ul>}
            {!!r.adds?.length && <span className="cf-why">The file also gives: {r.adds.join(", ")}.</span>}
            {r.others?.map((o, i) => (
              <span key={i} className="cf-other">
                {r.disputed ? "Another file says" : "Also"}: {o.found}
                <Pages places={o.places} />
                <Button size="sm" loading={busy === r.id} disabled={!!busy} onClick={() => onUse(i)} aria-label={`Use ${o.found} for ${r.label}`}>Use this one</Button>
              </span>
            ))}
          </dd>
        </div>
      </dl>
      <div className="cf-act">
        {!fresh && usable && r.found !== undefined && (
          <Button size="sm" loading={busy === r.id} disabled={!!busy} onClick={() => onUse()} aria-label={`${r.status === "differs" ? "Use the file's value" : "Add"}: ${r.label}${r.when ? `, ${r.when}` : ""}`}>
            {r.status === "missing" ? "Add" : r.status === "differs" ? "Use the file’s value" : "Add these"}
          </Button>
        )}
      </div>
    </li>
  );
}

/** Links to the pages a value was read from. */
export function Pages({ places, word }: { places: Place[]; word?: string }) {
  const open = useViewer();
  const [all, setAll] = useState(false);
  const shown = all ? places : places.slice(0, 2);
  return (
    <span className="cf-pages">
      {word && <span>{word}</span>}
      {shown.map((p, i) => (
        <button key={i} type="button" className="lk" onClick={() => open({ doc: p.doc, name: p.name, page: p.page, quote: p.quote })}>{p.name}, page {p.page}</button>
      ))}
      {places.length > shown.length && <button type="button" className="lk" onClick={() => setAll(true)}>and {places.length - shown.length} more</button>}
    </span>
  );
}

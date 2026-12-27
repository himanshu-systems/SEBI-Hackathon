"use client";
/* One page of an uploaded file, opened at the words a value or an answer was read from.
   Every figure this product takes from a file can be checked against the paper it came from. */
import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { download } from "@/lib/api";
import { sentence } from "@/lib/humanise";
import { ApiError, said } from "@/lib/http";
import { library, PageText } from "@/lib/library";
import { cellsOf } from "@/lib/rows";
import { Button, Skeleton } from "../ui";
import "./files.css";

export interface At { doc: string; name: string; page: number; quote?: string; pages?: number | null }

const Open = createContext<(at: At) => void>(() => {});
export const useViewer = () => useContext(Open);

export function ViewerHost({ children }: { children: React.ReactNode }) {
  const [at, setAt] = useState<At | null>(null);
  return (
    <Open.Provider value={setAt}>
      {children}
      {at && <PageViewer key={`${at.doc} ${at.page} ${at.quote}`} at={at} onClose={() => setAt(null)} />}
    </Open.Provider>
  );
}

interface Shown { url?: string; mark?: number | null; text?: PageText; problem?: string }

function PageViewer({ at, onClose }: { at: At; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState(at.page);
  const [pages, setPages] = useState(at.pages ?? null);
  const [asText, setAsText] = useState(false);
  const [drawable, setDrawable] = useState(true);
  const [shown, setShown] = useState<Shown | null>(null);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");
  const quote = page === at.page ? at.quote ?? "" : "";

  useEffect(() => { if (!dialog.current?.open) dialog.current?.showModal(); }, []);

  useEffect(() => {
    if (pages !== null) return;
    const stop = new AbortController();
    library.about(at.doc, stop.signal).then((d) => setPages(d.pages), () => {});
    return () => stop.abort();
  }, [at.doc, pages]);

  useEffect(() => {
    const stop = new AbortController();
    let url = "";
    setShown(null);
    pane.current?.scrollTo(0, 0);
    (async () => {
      if (!asText && drawable) {
        try {
          const got = await library.picture(at.doc, page, quote, 1.6, stop.signal);
          if (stop.signal.aborted) return;
          url = URL.createObjectURL(got.picture);
          return setShown({ url, mark: got.mark });
        } catch (e) {
          if (stop.signal.aborted) return;
          const code = e instanceof ApiError ? e.statusCode : undefined;
          if (code !== 404 && code !== 422) return setShown({ problem: said(e) });
          if (code === 404) setDrawable(false);             // Word, Excel and text files have no picture, only their words
        }
      }
      try {
        const text = await library.page(at.doc, page, stop.signal);
        if (!stop.signal.aborted) setShown({ text });
      } catch (e) {
        if (!stop.signal.aborted) setShown({ problem: said(e) });
      }
    })();
    return () => { stop.abort(); if (url) URL.revokeObjectURL(url); };
  }, [at.doc, page, quote, asText, drawable]);

  const go = (n: number) => { if (n >= 1 && (pages === null || n <= pages)) setPage(n); };
  const save = async () => {
    setSaving(true); setProblem("");
    try { download(await library.original(at.doc), at.name); }
    catch (e) { setProblem(said(e)); }
    finally { setSaving(false); }
  };
  const label = shown?.text?.label;

  return (
    <dialog ref={dialog} className="pg" aria-label={`${at.name}, page ${page}`} onClose={onClose}
            onClick={(e) => { if (e.target === dialog.current) dialog.current?.close(); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowLeft") go(page - 1);
              if (e.key === "ArrowRight") go(page + 1);
            }}>
      <div className="pg-in">
        <header className="pg-head">
          <div className="pg-title">
            <h2>{at.name}</h2>
            <p aria-live="polite">
              {label && !/^page \d+$/.test(label) ? label : <>Page {page}{pages ? ` of ${pages.toLocaleString("en-IN")}` : ""}</>}
            </p>
          </div>
          <div className="pg-tools">
            <Button size="sm" onClick={() => go(page - 1)} disabled={page <= 1}>Previous</Button>
            <Button size="sm" onClick={() => go(page + 1)} disabled={pages !== null && page >= pages}>Next</Button>
            {drawable && <Button size="sm" aria-pressed={asText} onClick={() => setAsText((v) => !v)}>{asText ? "Show the page" : "Show as text"}</Button>}
            <Button size="sm" onClick={save} loading={saving}>Download file</Button>
            <Button size="sm" onClick={() => dialog.current?.close()}>Close</Button>
          </div>
        </header>
        {problem && <p className="pg-note t-red" role="alert">{problem}</p>}
        {quote && shown && !shown.problem && <Marking shown={shown} quote={quote} />}
        <div className="pg-pane" ref={pane} tabIndex={0} role="region" aria-label="The page">
          {!shown && <Skeleton h={520} />}
          {shown?.problem && <p className="pg-fail" role="alert">{shown.problem}</p>}
          {shown?.url && (
            // eslint-disable-next-line @next/next/no-img-element -- a private picture the server draws; there is nothing to optimise
            <img src={shown.url} alt={`Page ${page} of ${at.name}`}
                 onLoad={(e) => { if (shown.mark != null) pane.current?.scrollTo(0, shown.mark * e.currentTarget.clientHeight - 140); }} />
          )}
          {shown?.text && <Words text={shown.text} quote={quote} />}
        </div>
      </div>
    </dialog>
  );
}

const plain = (s: string) => s.replace(/\s+/g, " ").trim().toLowerCase();

/** Where the quoted words are in a paragraph, whatever its line breaks. */
function find(text: string, quote: string): [number, number] | null {
  for (const part of [quote, ...quote.split("\n")]) {
    const words = part.trim().split(/\s+/).filter(Boolean);
    if (words.length === 0 || words.join("").length < 3) continue;
    const m = new RegExp(words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"), "i").exec(text);
    if (m) return [m.index, m.index + m[0].length];
  }
  return null;
}

const isMarkedRow = (row: string, quote: string) => {
  const a = plain(row), b = plain(quote);
  return !!a && !!b && (quote.split("\n").some((line) => plain(line) === a) || (b.length > 5 && a.includes(b)) || (a.length > 11 && b.includes(a)));
};

function Marking({ shown, quote }: { shown: Shown; quote: string }) {
  const marked = shown.url ? shown.mark != null
    : !!shown.text?.blocks.some((b) => (b.kind === "row" ? isMarkedRow(b.text, quote) : find(b.text, quote)));
  return marked
    ? <p className="pg-note">The words it was read from are marked.</p>
    : <p className="pg-note">It was read from these words, which could not be marked on the page: “{quote.replace(/\s*\|\s*/g, "  ").slice(0, 300)}”</p>;
}

function Words({ text, quote }: { text: PageText; quote: string }) {
  const first = useRef<HTMLElement | null>(null);
  useEffect(() => { first.current?.scrollIntoView({ block: "center" }); }, [text]);
  // Neighbouring table rows are drawn as one table.
  const groups = useMemo(() => {
    const out: any[] = [];
    for (const b of text.blocks) {
      const last = out[out.length - 1];
      if (b.kind !== "row") out.push(b);
      else if (last?.rows) { last.rows.push(cellsOf(b.text)); last.raw.push(b.text); }
      else out.push({ rows: [cellsOf(b.text)], raw: [b.text] });
    }
    return out;
  }, [text]);
  const mark = (el: HTMLElement | null) => { if (el && !first.current) first.current = el; };
  return (
    <div className="pg-text">
      {text.method === "ocr" && <p className="pg-scan">Read from a scan{text.confidence != null ? `, with ${Math.round(text.confidence)}% certainty` : ""}. Check it against the page itself.</p>}
      {text.problem && <p className="pg-scan">{sentence(text.problem)}</p>}
      {!text.blocks.length && !text.problem && <p>No text was found on this page.</p>}
      {groups.map((b: any, i: number) => {
        if (b.rows) return (
          <div className="pg-tablewrap" key={i}><table><tbody>
            {b.rows.map((cells: string[], r: number) => {
              const on = !!quote && isMarkedRow(b.raw[r], quote);
              return <tr key={r} className={on ? "is-marked" : undefined} ref={on ? mark : undefined}>{cells.map((c, j) => <td key={j}>{c}</td>)}</tr>;
            })}
          </tbody></table></div>
        );
        const at = quote ? find(b.text, quote) : null;
        const words = at ? <>{b.text.slice(0, at[0])}<mark ref={mark}>{b.text.slice(at[0], at[1])}</mark>{b.text.slice(at[1])}</> : b.text;
        return b.kind === "heading" ? <h3 key={i}>{words}</h3> : <p key={i}>{b.bold ? <b>{words}</b> : words}</p>;
      })}
    </div>
  );
}

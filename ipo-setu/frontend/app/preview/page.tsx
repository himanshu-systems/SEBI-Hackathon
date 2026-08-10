"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, loadIssuer, PreviewResult, PreviewBlock, ValidationResult, Severity } from "@/lib/api";
import { AppShell } from "@/components/AppShell";
import { SheetSkeleton, Working, STAGES } from "@/components/Loading";
import { FirstRun } from "@/components/Explain";
import { Badge, Button, Empty, Skeleton } from "@/components/ui";
import "./preview.css";

/* ---------------------------------------------------------------------------
   Split preview: the document on the left, what is still open in it on the
   right. The blocks come from /api/preview/prospectus, which runs the same
   chapter functions as the .docx generator against a recording sink — the
   backend test asserts the two agree string for string, in document order. So
   what is on screen here is what downloads, not an approximation of it.
   --------------------------------------------------------------------------- */

const SEV_LABEL: Record<Severity, string> = {
  RED: "BLOCKING", NEEDS_INPUT: "NEEDS INPUT", AMBER: "CONFIRM", GREEN: "PASSED", INFO: "NOTE",
};
const SEV_TONE: Record<Severity, string> = {
  RED: "red", NEEDS_INPUT: "needs", AMBER: "amber", GREEN: "green", INFO: "neutral",
};

/** Renders `[●]` as the designed mark wherever it appears in generated text. */
function withBlanks(text: string, key: string) {
  const parts = text.split("[●]");
  if (parts.length === 1) return text;
  return parts.map((p, i) => (
    <span key={`${key}-${i}`}>
      {p}{i < parts.length - 1 && <span className="ui-blank" title="Not yet supplied">[●]</span>}
    </span>
  ));
}

const countBlanks = (b: PreviewBlock): number => {
  const hits = (s: string) => (s.match(/\[●\]/g) || []).length;
  switch (b.kind) {
    case "para": case "note": case "heading": case "bar": case "section":
      return hits(b.text);
    case "table":
      return b.headers.reduce((n, h) => n + hits(h), 0)
           + b.rows.reduce((n, r) => n + r.reduce((m, c) => m + hits(String(c)), 0), 0);
    default: return 0;
  }
};

export default function PreviewPage() {
  const [doc, setDoc] = useState<PreviewResult | null>(null);
  const [val, setVal] = useState<ValidationResult | null>(null);
  const [issuerName, setIssuerName] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const [active, setActive] = useState(0);        // index into the outline
  const [busy, setBusy] = useState(false);
  const issuerRef = useRef<any>(null);
  const paneRef = useRef<HTMLDivElement>(null);
  const chapterRefs = useRef<(HTMLDivElement | null)[]>([]);

  useEffect(() => {
    let dead = false;
    (async () => {
      try {
        const { issuer } = await loadIssuer();
        issuerRef.current = issuer;
        if (dead) return;
        setIssuerName(issuer?.identity?.legalName ?? "");
        const [p, v] = await Promise.all([api.previewProspectus(issuer), api.validate(issuer)]);
        if (dead) return;
        setDoc(p); setVal(v);
      } catch (e: any) {
        if (!dead) { setErr(String(e?.message || e)); setIssuerName("Could not load"); }
      }
    })();
    return () => { dead = true; };
  }, []);

  /* Blocks sliced per outline entry, so each chapter can be rendered and measured
     on its own. */
  const chunks = useMemo(() => {
    if (!doc) return [];
    const { chapters, blocks } = doc;
    const out = chapters.map((c, i) => ({
      ...c,
      blocks: blocks.slice(c.at, chapters[i + 1]?.at ?? blocks.length),
    }));
    // Everything before the first section heading is the cover page and the table of
    // contents. It is in the .docx, so it has to be in the preview.
    const firstAt = chapters[0]?.at ?? blocks.length;
    if (firstAt > 0) {
      out.unshift({ at: 0, level: 0 as const, num: null,
                    title: "Cover and contents", blocks: blocks.slice(0, firstAt) });
    }
    return out;
  }, [doc]);

  const blanksPerChunk = useMemo(
    () => chunks.map((c) => c.blocks.reduce((n, b) => n + countBlanks(b), 0)), [chunks]);
  const totalBlanks = blanksPerChunk.reduce((a, b) => a + b, 0);

  // Which chapter is being read: whichever heading is nearest the top of the pane.
  useEffect(() => {
    const pane = paneRef.current;
    if (!pane || !chunks.length) return;
    const onScroll = () => {
      let best = 0;
      for (let i = 0; i < chapterRefs.current.length; i++) {
        const el = chapterRefs.current[i];
        if (el && el.offsetTop - pane.scrollTop <= 120) best = i;
      }
      setActive(best);
    };
    pane.addEventListener("scroll", onScroll, { passive: true });
    return () => pane.removeEventListener("scroll", onScroll);
  }, [chunks.length]);

  const jump = (i: number) => {
    const el = chapterRefs.current[i], pane = paneRef.current;
    if (el && pane) pane.scrollTo({ top: el.offsetTop - 16, behavior: "smooth" });
  };

  /* Findings whose fields or title mention the chapter being read. A rough match
     deliberately: it surfaces candidates for the reader to judge, and the count is
     always shown so an empty panel never reads as "nothing wrong here". */
  const chapterFindings = useMemo(() => {
    if (!val || !chunks[active]) return [];
    const words = chunks[active].title.toLowerCase()
      .replace(/[^a-z ]/g, " ").split(/\s+/).filter((w) => w.length > 4);
    if (!words.length) return [];
    return val.findings.filter((f) => {
      if (f.severity === "GREEN") return false;
      const hay = (f.title + " " + f.message + " " + f.fields.join(" ")).toLowerCase();
      return words.some((w) => hay.includes(w));
    });
  }, [val, chunks, active]);

  const download = async () => {
    if (!issuerRef.current) return;
    setBusy(true);
    try {
      const blob = await api.generateProspectus(issuerRef.current);
      const { download: dl } = await import("@/lib/api");
      dl(blob, `${(issuerName || "issuer").replace(/\s+/g, "-")}-DRHP.docx`);
    } catch (e: any) { setErr(String(e?.message || e)); }
    finally { setBusy(false); }
  };

  return (
    <AppShell
      current="/preview" mainId="preview-main"
      crumb={<><b>{issuerName === null ? "Loading…" : (issuerName || "Unnamed issuer")}</b>{doc && ` · ${doc.chapters.filter(c => c.level === 1).length} chapters`}</>}
      badge={doc && (totalBlanks > 0
        ? <Badge tone="needs" dot>{totalBlanks} unfilled</Badge>
        : <Badge tone="green" dot>nothing unfilled</Badge>)}>

      {/* The document supplies its own h2/h3/h4 outline, which a screen reader can
          navigate; this is the page heading those nest under. Its visual equivalent
          is the breadcrumb. */}
      <h1 className="sr-only">
        Document preview — {issuerName || "issuer"} draft red herring prospectus
      </h1>

      <FirstRun id="preview-intro" title="Read the document before you download it"
                next="Click a chapter with a blue number next to it to see what is missing.">
        <p>
          This is the actual prospectus, not a mock-up — it runs the same code that builds the
          Word file. Blue <span className="ui-blank">[●]</span> marks are gaps: a figure or an
          image nobody has supplied yet. The list on the left shows how many are left in each
          chapter.
        </p>
      </FirstRun>

      {err && <Empty icon="⚠" title="Could not render the preview" body={err} />}

      {!doc && !err && (
        <div className="pv-split">
          <div className="pv-outline">
            {Array.from({ length: 9 }, (_, i) => (
              <span key={i} className="ui-skel" aria-hidden
                    style={{ width: `${86 - (i % 4) * 13}%`, height: 11, margin: "10px 8px" }} />
            ))}
          </div>
          <div className="pv-page"><SheetSkeleton /></div>
          <aside className="pv-inspect"><Working stages={[...STAGES.preview]} /></aside>
        </div>
      )}

      {doc && (
        <div className="pv-split">
          {/* ------------------------------------------------------- outline */}
          <nav className="pv-outline" aria-label="Document outline">
            <div className="pv-outhead">
              Contents
              <span className="pv-outcount">{chunks.filter((c) => c.level === 1).length}</span>
            </div>
            <ol>
              {chunks.map((c, i) => (
                <li key={`${c.at}-${c.title}`}>
                  <button type="button" onClick={() => jump(i)}
                          aria-current={i === active ? "true" : undefined}
                          className={c.level === 0 ? "pv-outsec" : "pv-outch"}>
                    {c.level === 1 && <span className="pv-outnum">{c.num}</span>}
                    <span className="pv-outtitle">{c.title}</span>
                    {blanksPerChunk[i] > 0 && (
                      <span className="pv-outblank" title={`${blanksPerChunk[i]} unfilled`}>
                        {blanksPerChunk[i]}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ol>
          </nav>

          {/* ---------------------------------------------------- document */}
          <div className="pv-page" ref={paneRef} tabIndex={0}
               aria-label="Document preview, scrollable">
            <div className="pv-sheet">
              {chunks.map((c, i) => (
                <div key={`${c.at}-${c.title}`}
                     ref={(el) => { chapterRefs.current[i] = el; }}>
                  {c.blocks.map((b, j) => <Block key={j} b={b} k={`${i}-${j}`} />)}
                </div>
              ))}
            </div>
          </div>

          {/* --------------------------------------------------- inspector */}
          <aside className="pv-inspect" aria-label="What is open in this chapter">
            <div className="pv-inshead">
              <div className="pv-inseyebrow">Reading</div>
              <div className="pv-institle">{chunks[active]?.title}</div>
            </div>

            <div className="pv-instat">
              <div>
                <div className="pv-insn">{blanksPerChunk[active] ?? 0}</div>
                <div className="pv-insl">unfilled in this chapter</div>
              </div>
              <div>
                <div className="pv-insn">{chapterFindings.length}</div>
                <div className="pv-insl">open findings that mention it</div>
              </div>
            </div>

            {chapterFindings.length === 0
              ? <p className="pv-insnone">
                  No open finding names this chapter. That is not a clearance — it means
                  no rule matched on its title.
                </p>
              : <div className="pv-insrows">
                  {chapterFindings.slice(0, 12).map((f, i) => (
                    <div className={`pv-insrow t-${SEV_TONE[f.severity]}`} key={f.rule_id + i}>
                      <div className="pv-insrowhead">
                        <span className="pv-inssev">{SEV_LABEL[f.severity]}</span>
                        <span className="pv-insrid">{f.rule_id}</span>
                      </div>
                      <div className="pv-insrowttl">{f.title}</div>
                      <p className="ui-cite">{f.citation}</p>
                    </div>
                  ))}
                </div>}

            <div className="pv-insfoot">
              <Button variant="primary" onClick={download} loading={busy}>
                {busy ? "Building…" : "Download .docx"}
              </Button>
              {busy && <Working stages={[...STAGES.generate]} className="working-inline" />}
              <p className="pv-insnote">
                What you are reading is what downloads. The preview and the file run
                the same chapter functions; the backend test asserts they agree string
                for string.
              </p>
            </div>
          </aside>
        </div>
      )}
    </AppShell>
  );
}

function Block({ b, k }: { b: PreviewBlock; k: string }) {
  switch (b.kind) {
    case "break":
      return <div className="pv-break" aria-hidden />;
    case "asset":
      // The visual [●]: an image that has not been supplied is drawn and named,
      // never silently omitted.
      return (
        <figure className="pv-assetframe">
          <span className="ui-blank" aria-hidden>[●]</span>
          <figcaption>
            <b>{b.label}</b>
            <span>To be supplied by: {b.owner}</span>
          </figcaption>
        </figure>
      );
    case "assetimage":
      return <figure className="pv-assetimg"><figcaption>{b.caption || "Image"}</figcaption></figure>;
    case "section":
      return <h2 className="pv-section">{b.text}</h2>;
    case "chapter":
      return <h3 className="pv-chapter">{b.num}. {b.text}</h3>;
    case "bar":
      return <div className="pv-bar">{withBlanks(b.text, k)}</div>;
    case "heading":
      return <h4 className="pv-heading">{withBlanks(b.text, k)}</h4>;
    case "note":
      return <p className={"pv-note" + (b.italic ? " i" : "")}>{withBlanks(b.text, k)}</p>;
    case "para":
      return (
        <p className={"pv-para" + (b.bold ? " b" : "") + (b.italic ? " i" : "")}
           style={{ textAlign: b.align as any }}>
          {withBlanks(b.text, k)}
        </p>
      );
    case "table":
      return (
        <div className="pv-tablewrap">
          <table className="pv-table">
            {b.headers.length > 0 && (
              <thead><tr>{b.headers.map((h, i) => <th key={i}>{withBlanks(h, `${k}h${i}`)}</th>)}</tr></thead>
            )}
            <tbody>
              {b.rows.map((r, i) => (
                <tr key={i}>{r.map((c, j) => <td key={j}>{withBlanks(String(c), `${k}c${i}${j}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    default:
      return null;
  }
}

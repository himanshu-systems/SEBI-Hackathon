"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, loadIssuer, fileToBase64, ExtractorKind, ExtractionFragment, EvidenceResult, DRAFT_KEY, DOCS_VERSIONS_KEY } from "@/lib/api";
import { persistKV, restoreKV } from "@/lib/storage";
import { AppShell } from "@/components/AppShell";
import { Working, STAGES } from "@/components/Loading";
import { FirstRun } from "@/components/Explain";
import { Badge, Button, Card, Empty, Skeleton, GroupedSelect } from "@/components/ui";
import "./documents.css";

/* ---------------------------------------------------------------------------
   Upload centre. Drop a document, pick what it is, and the matching extractor
   reads it — the same /api/extract/{kind} the studio uses, so what is proposed
   here is what the studio would propose.

   Version history persists to localStorage under DOCS_VERSIONS_KEY (metadata and
   extraction results only — never the raw file bytes, which this component never
   holds in state to begin with), so a step switch, a stray refresh, or a closed
   tab never costs an extraction that already ran against a live model. It is
   cleared by the studio's IssuerStep whenever a wholesale new issuer is loaded,
   since a version list read against one issuer is not valid for another.
   --------------------------------------------------------------------------- */

type VersionState = "reading" | "extracting" | "done" | "failed";

interface Version {
  id: string;
  n: number;
  name: string;
  size: number;
  at: string;
  state: VersionState;
  kind: string;
  fragment?: ExtractionFragment;
  error?: string;
}

const fmtSize = (b: number) =>
  b < 1024 ? `${b} B` : b < 1024 * 1024 ? `${(b / 1024).toFixed(0)} KB`
                                        : `${(b / 1024 / 1024).toFixed(1)} MB`;

const STATE_LABEL: Record<VersionState, string> = {
  reading: "Reading", extracting: "Extracting", done: "Read", failed: "Failed",
};
const STATE_TONE: Record<VersionState, "neutral" | "accent" | "green" | "red"> = {
  reading: "neutral", extracting: "accent", done: "green", failed: "red",
};

// The backend's extractor groups are internal keys, not copy — map them to what a
// promoter actually reads on this page.
const GROUP_LABEL: Record<string, string> = {
  financials: "Financials",
  identity: "Company identity",
  capitalStructure: "Capital structure",
  people: "People",
  objects: "Objects of the issue",
  legal: "Legal & regulatory",
};

export default function DocumentsPage() {
  const [kinds, setKinds] = useState<ExtractorKind[]>([]);
  const [ev, setEv] = useState<EvidenceResult | null>(null);
  const [issuerName, setIssuerName] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const [kind, setKind] = useState("");
  const [versions, setVersionsRaw] = useState<Version[]>([]);
  const [dragging, setDragging] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const seq = useRef(0);

  // Every call site already uses a functional update (setVersions(prev => ...)) — wrap
  // the setter so each change persists to localStorage right where it happens, rather
  // than via a separate watcher effect (which would race the restore effect below: on
  // mount, an effect keyed on [versions] runs with the pre-restore closure value and
  // would overwrite the just-restored data with the initial empty array).
  const setVersions = useCallback((updater: (prev: Version[]) => Version[]) => {
    setVersionsRaw((prev) => {
      const next = updater(prev);
      persistKV(DOCS_VERSIONS_KEY, JSON.stringify(next));
      return next;
    });
  }, []);

  // Restore once, on mount — same "never lose expensive work to a step switch or reload"
  // principle as the studio's own draft restore (app/studio/page.tsx, DRAFT_KEY). Falls
  // back to IndexedDB if localStorage came back empty (see lib/storage.ts).
  useEffect(() => {
    (async () => {
      try {
        const saved = JSON.parse((await restoreKV(DOCS_VERSIONS_KEY)) || "null");
        if (Array.isArray(saved)) setVersionsRaw(saved);
      } catch {}
    })();
  }, []);

  useEffect(() => {
    let dead = false;
    (async () => {
      try {
        const { issuer } = await loadIssuer();
        if (dead) return;
        setIssuerName(issuer?.identity?.legalName ?? "");
        const [k, e] = await Promise.all([api.extractKinds(), api.evidence(issuer)]);
        if (dead) return;
        setKinds(k.kinds);
        setKind(k.kinds[0]?.kind ?? "");
        setEv(e);
      } catch (e: any) {
        // Otherwise issuerName stays "" forever on a failed load, and the crumb reads
        // "Loading…" permanently instead of reflecting that something actually went wrong.
        if (!dead) { setErr(String(e?.message || e)); setIssuerName("Could not load"); }
      }
    })();
    return () => { dead = true; };
  }, []);

  const byKind = useMemo(() => {
    const m = new Map<string, Version[]>();
    for (const v of versions) m.set(v.kind, [...(m.get(v.kind) ?? []), v]);
    // newest first within each slot
    for (const list of m.values()) list.sort((a, b) => b.n - a.n);
    return m;
  }, [versions]);

  const kindLabel = useCallback(
    (k: string) => kinds.find((x) => x.kind === k)?.label ?? k, [kinds]);

  const ingest = useCallback(async (files: FileList | File[]) => {
    if (!kind) return;
    const existing = versions.filter((v) => v.kind === kind).length;
    for (const [i, file] of Array.from(files).entries()) {
      const id = `${Date.now()}-${seq.current++}`;
      const v: Version = {
        id, n: existing + i + 1, name: file.name, size: file.size,
        at: new Date().toLocaleTimeString(), state: "reading", kind,
      };
      setVersions((prev) => [...prev, v]);
      // Open it immediately, not just on completion — otherwise the inspector panel keeps
      // showing "Nothing selected" for the whole read/extract wait (now several seconds to
      // tens of seconds against a live model), which reads as nothing having happened at
      // all. The Working loader below only ever renders for whatever is "open".
      setOpenId(id);
      const patch = (p: Partial<Version>) =>
        setVersions((prev) => prev.map((x) => (x.id === id ? { ...x, ...p } : x)));
      try {
        const dataUrl = await fileToBase64(file);
        patch({ state: "extracting" });
        const isPdf = /\.pdf$/i.test(file.name) || dataUrl.startsWith("data:application/pdf");
        const body = isPdf ? { pdfBase64: dataUrl } : { text: atob(dataUrl.split(",")[1] ?? "") };
        const fragment = await api.extract(kind, body);
        patch({ state: "done", fragment });
        setOpenId(id);
      } catch (e: any) {
        patch({ state: "failed", error: String(e?.message || e) });
      }
    }
  }, [kind, versions]);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault(); setDragging(false);
    if (e.dataTransfer.files?.length) ingest(e.dataTransfer.files);
  };

  const open = versions.find((v) => v.id === openId);

  return (
    <AppShell
      current="/documents" mainId="documents-main"
      crumb={<><b>{issuerName === null ? "Loading…" : (issuerName || "Unnamed issuer")}</b>{ev && ` · ${ev.summary.received}/${ev.summary.dueNow} evidence in`}</>}
      badge={versions.length > 0
        ? <Badge tone="accent" dot>{versions.length} uploaded this session</Badge>
        : undefined}>

      <FirstRun id="documents-intro" title="Drop a document and we read it"
                next="Pick what the file is in “Read this as”, then drop it in.">
        <p>Upload an audited statement, a board resolution or a search report and the matching reader pulls the figures out. Nothing is written to your record here — you accept each value in the studio, where you can check it against the page it came from.</p>
        <p>This page is for information you already have <i>as a file</i>. If a figure has no
          document behind it, don't invent one — key it in directly on the studio's{" "}
          <Link href="/studio" onClick={goToStudioWorklist}>Worklist step</Link>, under its
          “Enter” items.</p>
      </FirstRun>

      <div className="sh-head">
        <div>
          <h1>Documents</h1>
          <p>
            Drop a document and the matching extractor reads it. Nothing is written to the
            issuer until you accept it in the studio — this reads, proposes, and shows you
            what it found.
          </p>
        </div>
      </div>

      {err && <Empty icon="⚠" title="The backend did not answer" body={err} />}
      {!kinds.length && !err && <Skeleton h={220} />}

      {kinds.length > 0 && (
        <div className="dc">
          <div className="dc-left">
            {/* ------------------------------------------------------ dropzone */}
            <div className={"dc-drop" + (dragging ? " is-over" : "")}
                 onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
                 onDragLeave={() => setDragging(false)}
                 onDrop={onDrop}
                 onClick={() => inputRef.current?.click()}
                 onKeyDown={(e) => {
                   if (e.key === "Enter" || e.key === " ") { e.preventDefault(); inputRef.current?.click(); }
                 }}
                 role="button" tabIndex={0}
                 aria-label={`Upload a document as ${kindLabel(kind)}`}>
              <div className="dc-dropicon" aria-hidden>{dragging ? "⤓" : "◫"}</div>
              <p className="dc-droptitle">
                {dragging ? "Drop to read it" : "Drop a file, or click to choose"}
              </p>
              <p className="dc-dropsub">
                PDF is read directly; text files are read as text. Re-uploading the same slot
                keeps the earlier version rather than replacing it.
              </p>
              <input ref={inputRef} type="file" multiple hidden
                     accept=".pdf,.txt,.md,.csv,text/*,application/pdf"
                     onChange={(e) => { if (e.target.files) ingest(e.target.files); e.target.value = ""; }} />
            </div>

            <label className="dc-kind" htmlFor="dc-kind-select">
              <span className="dc-kindlabel">Read this as</span>
              <GroupedSelect
                id="dc-kind-select"
                ariaLabel="Read this as"
                value={kind}
                onChange={setKind}
                groups={Object.entries(
                  kinds.reduce<Record<string, ExtractorKind[]>>((acc, k) => {
                    (acc[k.group] ??= []).push(k); return acc;
                  }, {})
                ).map(([group, list]) => ({
                  label: GROUP_LABEL[group] ?? group,
                  options: list.map((k) => ({ value: k.kind, label: k.label })),
                }))}
              />
            </label>

            {/* -------------------------------------------------- version list */}
            {versions.length === 0
              ? <Card title="Uploads"><Empty icon="◫" title="Nothing uploaded yet"
                  body="Files you drop appear here, newest first, grouped by what they were read as." /></Card>
              : [...byKind.entries()].map(([k, list]) => (
                  <Card key={k} title={kindLabel(k)}
                        subtitle={`${list.length} version${list.length > 1 ? "s" : ""} this session`}>
                    <div className="dc-versions">
                      {list.map((v) => (
                        <button key={v.id} type="button"
                                className={"dc-version" + (openId === v.id ? " is-open" : "")}
                                onClick={() => setOpenId(v.id)} aria-pressed={openId === v.id}>
                          <span className="dc-vn">v{v.n}</span>
                          <span className="dc-vmain">
                            <span className="dc-vname">{v.name}</span>
                            <span className="dc-vmeta">
                              {fmtSize(v.size)} · {v.at}
                              {v.n === list.length && list.length > 1 && " · current"}
                            </span>
                          </span>
                          <Badge tone={STATE_TONE[v.state]} dot={v.state !== "done"}>
                            {STATE_LABEL[v.state]}
                          </Badge>
                        </button>
                      ))}
                    </div>
                  </Card>
                ))}
          </div>

          {/* ----------------------------------------------------- inspector */}
          <div className="dc-right">
            <Card title="What was read"
                  subtitle={open ? `${open.name} · v${open.n}` : "Select an upload to see its extraction."}>
              {!open && <Empty icon="⌕" title="Nothing selected"
                               body="Pick a version on the left to see the fields it proposed and the checks that ran on it." />}

              {open?.state === "failed" && (
                <div className="dc-fail">
                  <b>Extraction failed.</b>
                  <p>{open.error}</p>
                </div>
              )}

              {open && open.state !== "done" && open.state !== "failed" && (
                <Working stages={[...STAGES.extract]} />
              )}

              {open?.fragment && <Fragment f={open.fragment} />}
            </Card>

            {ev && (
              <Card title="Evidence coverage"
                    subtitle="What the register says is still outstanding for the draft filing.">
                <div className="dc-cov">
                  <div><b>{ev.summary.received}</b><span>received</span></div>
                  <div><b>{ev.summary.requested}</b><span>requested</span></div>
                  <div><b>{ev.summary.outstanding}</b><span>outstanding</span></div>
                  <div><b>{ev.summary.later}</b><span>due at RHP</span></div>
                </div>
                <div className="dc-covbar" role="img"
                     aria-label={`${ev.summary.pctComplete}% of items due now are received`}>
                  <div style={{ width: `${ev.summary.pctComplete}%` }} />
                </div>
                <p className="dc-covnote">
                  {ev.summary.pctComplete}% of the {ev.summary.dueNow} items due at this stage.
                  Uploading here does not mark an item received — that happens in the studio,
                  against the specific evidence slot.
                </p>
              </Card>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}

/* Extractors return their payload at the top level alongside the meta keys, and each
   kind returns a different shape — scalars for identity, an array of periods for
   financials. Render whatever comes back rather than assuming one schema. */
const META_KEYS = new Set(["kind", "group", "provenance", "checks"]);

function Fragment({ f }: { f: ExtractionFragment }) {
  const entries = Object.entries(f).filter(([k, v]) =>
    !META_KEYS.has(k) && v !== null && v !== undefined && v !== "" &&
    !(Array.isArray(v) && v.length === 0));
  const scalars = entries.filter(([, v]) => typeof v !== "object");
  const tables = entries.filter(([, v]) =>
    Array.isArray(v) && v.length > 0 && typeof v[0] === "object");
  const objects = entries.filter(([, v]) =>
    typeof v === "object" && !Array.isArray(v));

  const checks = f.checks ?? [];
  const prov = f.provenance;

  return (
    <div className="dc-frag">
      {prov && (
        <p className="dc-prov">
          Read by <b>{prov.extractedBy?.live
            ? `${prov.extractedBy.provider} ${prov.extractedBy.model ?? ""}`.trim()
            : prov.extractedBy?.degradedFrom
              ? `offline mock — ${prov.extractedBy.degradedFrom} unavailable`
              : "offline mock"}</b>
          {prov.source && <> from <code>{prov.source}</code></>}
          {!prov.extractedBy?.live && (
            prov.extractedBy?.degradedFrom
              ? <> — {prov.extractedBy.degradedFrom} could not be reached just now
                   {prov.extractedBy.degradedReason ? ` (${prov.extractedBy.degradedReason})` : ""}, so
                   these are placeholder values, not a reading of your file. This usually means the
                   provider's rate limit was hit — try again in a minute.</>
              : <> — no model is configured, so these values are a stub the backend returns
                   to keep the flow testable. They are not a reading of your file.</>
          )}
        </p>
      )}

      {entries.length === 0 && (
        <p className="dc-none">The extractor returned no fields for this document.</p>
      )}

      {scalars.length > 0 && (
        <dl className="dc-fields">
          {scalars.map(([k, v]) => (
            <div key={k}><dt>{k}</dt><dd>{String(v)}</dd></div>
          ))}
        </dl>
      )}

      {objects.map(([k, v]) => (
        <dl className="dc-fields" key={k}>
          {Object.entries(v as Record<string, unknown>).map(([ik, iv]) => (
            <div key={ik}>
              <dt>{k}.{ik}</dt>
              <dd>{typeof iv === "object" ? JSON.stringify(iv) : String(iv)}</dd>
            </div>
          ))}
        </dl>
      ))}

      {tables.map(([k, rows]) => {
        const list = rows as Record<string, unknown>[];
        const cols = [...new Set(list.flatMap((r) => Object.keys(r)))];
        return (
          <div className="dc-fragtable" key={k}>
            <div className="dc-checkhead">{k} — {list.length}</div>
            <div className="dc-fragtablewrap">
              <table>
                <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                <tbody>
                  {list.map((r, i) => (
                    <tr key={i}>
                      {cols.map((c) => (
                        <td key={c}>
                          {r[c] === null || r[c] === undefined
                            ? <span className="ui-blank" title={`Not supplied: ${c}`}>[●]</span>
                            : typeof r[c] === "object" ? JSON.stringify(r[c]) : String(r[c])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        );
      })}

      <div className="dc-checks">
        <div className="dc-checkhead">
          Checks that ran on it {checks.length === 0 && <span className="dc-checknone">— none</span>}
        </div>
        {checks.map((c, i) => (
          <div className={"dc-check " + (c.ok ? "ok" : "no")} key={i}>
            <span aria-hidden>{c.ok ? "✓" : "✗"}</span>
            <span>{c.check}{c.detail && <em> — {c.detail}</em>}</span>
          </div>
        ))}
      </div>

      <p className="dc-fragnote">
        Nothing here is written to the issuer. Accept it in the studio, field by field,
        where each value can be checked against the document it came from —{" "}
        <Link href="/studio" onClick={goToStudioWorklist}>open the Worklist step →</Link>
      </p>
    </div>
  );
}

/* Jumps straight to the Worklist step (index 1 of STEPS in app/studio/page.tsx) rather
   than wherever the studio was last left — the studio reads its active step from the
   same DRAFT_KEY draft it always persists to, so writing it here is enough to steer
   the next page load without touching the studio's own routing logic. */
function goToStudioWorklist() {
  try {
    const saved = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}");
    persistKV(DRAFT_KEY, JSON.stringify({ ...saved, step: 1 }));
  } catch {}
}

"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, loadIssuer, ValidationResult, Finding, Severity, DRAFT_KEY } from "@/lib/api";
import { persistKV } from "@/lib/storage";
import { AppShell } from "@/components/AppShell";
import { humaniseShort } from "@/lib/humanise";
import { RowsSkeleton, Working, STAGES } from "@/components/Loading";
import { FirstRun } from "@/components/Explain";
import { Badge, Button, Empty, Skeleton, Input } from "@/components/ui";
import "./findings.css";

/* ---------------------------------------------------------------------------
   The whole validation pass as one table: sort, filter, search, bulk select,
   sticky header, and windowed rendering so the row count can grow without the
   table getting slower.

   The second line of each row is the finding message, not its citation: rules
   that fire once per party (EV-01 fires nine times here) share a title AND a
   citation, so showing either would render nine identical-looking rows. The
   citation is in the detail panel, where it is never truncated.
   --------------------------------------------------------------------------- */

const SEV_LABEL: Record<Severity, string> = {
  RED: "BLOCKING", NEEDS_INPUT: "NEEDS INPUT", AMBER: "CONFIRM", GREEN: "PASSED", INFO: "NOTE",
};
const SEV_TONE: Record<Severity, string> = {
  RED: "red", NEEDS_INPUT: "needs", AMBER: "amber", GREEN: "green", INFO: "neutral",
};
const SEV_RANK: Severity[] = ["RED", "NEEDS_INPUT", "AMBER", "INFO", "GREEN"];
const CAT_LABEL: Record<string, string> = {
  ELIGIBILITY: "Eligibility", OFFER_STRUCTURE: "Offer structure", CONSISTENCY: "Arithmetic ties",
  COMPLETENESS: "Completeness", EVIDENCE: "Evidence", EXCHANGE_REVIEW: "Exchange review",
  ADVISORY: "Advisory",
};

type SortKey = "severity" | "rule_id" | "category" | "title";
type Dir = "asc" | "desc";

const ROW_H = 68;         // fixed row height — what makes windowing possible
const OVERSCAN = 6;

export default function FindingsPage() {
  const [val, setVal] = useState<ValidationResult | null>(null);
  const [issuerName, setIssuerName] = useState<string | null>(null);
  const [err, setErr] = useState("");

  const [q, setQ] = useState("");
  const [sev, setSev] = useState<Severity | "ALL" | "OPEN">("OPEN");
  const [cat, setCat] = useState<string>("ALL");
  const [sort, setSort] = useState<SortKey>("severity");
  const [dir, setDir] = useState<Dir>("asc");
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [expanded, setExpanded] = useState<string | null>(null);

  const scroller = useRef<HTMLDivElement>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [viewH, setViewH] = useState(600);

  useEffect(() => {
    let dead = false;
    (async () => {
      try {
        const { issuer } = await loadIssuer();
        if (dead) return;
        setIssuerName(issuer?.identity?.legalName ?? "");
        const v = await api.validate(issuer);
        if (!dead) setVal(v);
      } catch (e: any) {
        if (!dead) { setErr(String(e?.message || e)); setIssuerName("Could not load"); }
      }
    })();
    return () => { dead = true; };
  }, []);

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setViewH(el.clientHeight));
    ro.observe(el);
    setViewH(el.clientHeight);
    return () => ro.disconnect();
  }, [val]);

  const key = (f: Finding, i: number) => `${f.rule_id}#${i}`;

  const rows = useMemo(() => {
    if (!val) return [];
    const needle = q.trim().toLowerCase();
    let out = val.findings.map((f, i) => ({ f, k: key(f, i) }));

    if (sev === "OPEN") out = out.filter(({ f }) => f.severity !== "GREEN");
    else if (sev !== "ALL") out = out.filter(({ f }) => f.severity === sev);
    if (cat !== "ALL") out = out.filter(({ f }) => f.category === cat);
    if (needle) {
      out = out.filter(({ f }) =>
        (f.title + " " + f.message + " " + f.rule_id + " " + f.citation + " " +
         f.fields.join(" ")).toLowerCase().includes(needle));
    }

    const cmp = (a: Finding, b: Finding) => {
      switch (sort) {
        case "severity": return SEV_RANK.indexOf(a.severity) - SEV_RANK.indexOf(b.severity);
        case "rule_id": return a.rule_id.localeCompare(b.rule_id);
        case "category": return a.category.localeCompare(b.category);
        case "title": return a.title.localeCompare(b.title);
      }
    };
    out.sort((x, y) => (dir === "asc" ? 1 : -1) * (cmp(x.f, y.f) || x.f.rule_id.localeCompare(y.f.rule_id)));
    return out;
  }, [val, q, sev, cat, sort, dir]);

  const categories = useMemo(() => {
    if (!val) return [];
    const m = new Map<string, number>();
    for (const f of val.findings) m.set(f.category, (m.get(f.category) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [val]);

  // --- windowing ---------------------------------------------------------
  const first = Math.max(0, Math.floor(scrollTop / ROW_H) - OVERSCAN);
  const count = Math.min(rows.length - first, Math.ceil(viewH / ROW_H) + OVERSCAN * 2);
  const visible = rows.slice(first, first + count);

  const toggleSort = (k: SortKey) => {
    if (sort === k) setDir((d) => (d === "asc" ? "desc" : "asc"));
    else { setSort(k); setDir("asc"); }
  };

  const allPicked = rows.length > 0 && rows.every((r) => picked.has(r.k));
  const togglePickAll = () => {
    setPicked(allPicked ? new Set() : new Set(rows.map((r) => r.k)));
  };
  const togglePick = (k: string) => setPicked((p) => {
    const n = new Set(p); n.has(k) ? n.delete(k) : n.add(k); return n;
  });

  const copyPicked = async () => {
    const chosen = rows.filter((r) => picked.has(r.k)).map(({ f }) =>
      `${f.rule_id}\t${f.severity}\t${f.title}\t${f.citation}\t${f.message}`);
    const text = ["Rule\tSeverity\tCheck\tCitation\tDetail", ...chosen].join("\n");
    try { await navigator.clipboard.writeText(text); } catch {}
  };

  const th = (k: SortKey, label: string, cls?: string) => (
    <button type="button" className={"fd-th " + (cls ?? "")} onClick={() => toggleSort(k)}
            aria-sort={sort === k ? (dir === "asc" ? "ascending" : "descending") : "none"}>
      {label}<span className="fd-sortmark" aria-hidden>{sort === k ? (dir === "asc" ? "↑" : "↓") : "↕"}</span>
    </button>
  );

  return (
    <AppShell
      current="/findings" mainId="findings-main"
      crumb={<><b>{issuerName === null ? "Loading…" : (issuerName || "Unnamed issuer")}</b>{val && ` · ${val.summary.total} checks`}</>}
      badge={val && <Badge tone={val.summary.counts.RED ? "red" : "green"} dot>
        {val.summary.counts.RED ? `${val.summary.counts.RED} blocking` : "no blockers"}
      </Badge>}>

      <FirstRun id="findings-intro" title="Every check, and the rule behind it"
                next="Filter to “Needs input”, then go answer them in the studio's Worklist — this table is the reference copy.">
        <p>One row per check. Click any row to see the full detail, the exact regulation it comes from, and which fields of your record it looked at. Tick rows and copy them to paste into an email to your auditor or company secretary — this table is built for that handoff, not for working through item by item.</p>
        <p>To actually clear an open item, use the studio's{" "}
          <Link href="/studio" onClick={goToStudioWorklist}>Worklist step →</Link>{" "}
          — the same open questions, grouped by who has to answer each one.</p>
      </FirstRun>

      <div className="sh-head">
        <div>
          <h1>Findings</h1>
          <p>
            Every check from one validation pass, with the provision it enforces. Sortable,
            filterable, and selectable for handing to whoever has to answer it.
          </p>
        </div>
      </div>

      {err && <Empty icon="⚠" title="The backend did not answer" body={err} />}
      {!val && !err && (
        <div className="fd">
          <div className="fd-bar"><Working stages={[...STAGES.validate]} /></div>
          <div style={{ padding: "0 var(--s-4)" }}><RowsSkeleton n={7} /></div>
        </div>
      )}

      {val && (
        <>
        {val.summary.counts.NEEDS_INPUT > 0 && (
          <div className="diligence-cta">
            <span>
              <b>{val.summary.counts.NEEDS_INPUT} open question{val.summary.counts.NEEDS_INPUT === 1 ? "" : "s"}</b>{" "}
              in this table are waiting on a person. This table is the reference copy —
              answer them from the studio's Worklist instead.
            </span>
            <Link href="/studio" onClick={goToStudioWorklist} className="btn btn-primary btn-md">
              Open the Worklist →
            </Link>
          </div>
        )}
        <div className="fd">
          <div className="fd-bar">
            <Input value={q} onChange={(e) => setQ(e.target.value)} className="fd-search"
                   placeholder="Search title, detail, rule ID, citation or field…"
                   aria-label="Search findings" />
            <div className="sh-seg" role="group" aria-label="Filter by severity">
              {(["OPEN", "ALL", ...SEV_RANK] as const).map((s) => {
                const n = s === "OPEN" ? val.findings.filter((f) => f.severity !== "GREEN").length
                        : s === "ALL" ? val.summary.total
                        : val.summary.counts[s] ?? 0;
                return (
                  <button key={s} aria-pressed={sev === s} onClick={() => setSev(s)}>
                    {s === "OPEN" ? "Open" : s === "ALL" ? "All" : SEV_LABEL[s]} {n}
                  </button>
                );
              })}
            </div>
            <select className="ui-input fd-cat" value={cat} onChange={(e) => setCat(e.target.value)}
                    aria-label="Filter by category">
              <option value="ALL">All areas</option>
              {categories.map(([c, n]) => (
                <option key={c} value={c}>{CAT_LABEL[c] ?? c} ({n})</option>
              ))}
            </select>
          </div>

          {picked.size > 0 && (
            <div className="fd-bulk" role="status">
              <b>{picked.size}</b> selected
              <Button size="sm" variant="secondary" onClick={copyPicked}>Copy as TSV</Button>
              <Button size="sm" variant="ghost" onClick={() => setPicked(new Set())}>Clear</Button>
            </div>
          )}

          <div className="fd-tablehead" role="row">
            <label className="fd-pick">
              <input type="checkbox" checked={allPicked} onChange={togglePickAll}
                     aria-label={allPicked ? "Deselect all rows" : "Select all rows"} />
            </label>
            {th("severity", "Severity", "fd-c-sev")}
            {th("rule_id", "Rule", "fd-c-rid")}
            {th("title", "Check", "fd-c-title")}
            {th("category", "Area", "fd-c-cat")}
          </div>

          <div className="fd-scroll" ref={scroller}
               onScroll={(e) => setScrollTop((e.target as HTMLDivElement).scrollTop)}>
            {rows.length === 0
              ? <Empty icon="⌕" title="No finding matches"
                       body="Widen the severity filter, pick another area, or clear the search." />
              : <div className="fd-spacer" style={{ height: rows.length * ROW_H }}>
                  <div className="fd-window" style={{ transform: `translateY(${first * ROW_H}px)` }}>
                    {visible.map(({ f, k }) => (
                      <div key={k} className={`fd-row t-${SEV_TONE[f.severity]}`}
                           style={{ height: ROW_H }} role="row">
                        <label className="fd-pick">
                          <input type="checkbox" checked={picked.has(k)}
                                 onChange={() => togglePick(k)}
                                 aria-label={`Select ${f.rule_id}`} />
                        </label>
                        <span className="fd-c-sev fd-sev">{SEV_LABEL[f.severity]}</span>
                        <span className="fd-c-rid fd-rid">{f.rule_id}</span>
                        <button type="button" className="fd-c-title fd-title"
                                onClick={() => setExpanded(expanded === k ? null : k)}
                                aria-expanded={expanded === k}>
                          <span className="fd-titletext">{f.title}</span>
                          <span className="fd-cite">{f.message}</span>
                        </button>
                        <span className="fd-c-cat fd-cat-cell">{CAT_LABEL[f.category] ?? f.category}</span>
                      </div>
                    ))}
                  </div>
                </div>}
          </div>

          <div className="fd-foot">
            Showing <b>{rows.length}</b> of {val.summary.total} · rendering{" "}
            <b>{visible.length}</b> rows
            <span className="fd-footnote">
              — the table windows to what fits, so the row count can grow without it slowing down.
            </span>
          </div>

          {expanded && (() => {
            const hit = rows.find((r) => r.k === expanded);
            if (!hit) return null;
            const { f } = hit;
            return (
              <div className="fd-detail" role="region" aria-label={`Detail for ${f.rule_id}`}>
                <div className="fd-detailhead">
                  <span className={`fd-sev t-${SEV_TONE[f.severity]}`}>{SEV_LABEL[f.severity]}</span>
                  <span className="fd-rid">{f.rule_id}</span>
                  <b>{f.title}</b>
                  <Button size="sm" variant="ghost" onClick={() => setExpanded(null)}>Close</Button>
                </div>
                <p className="fd-detailmsg">{f.message}</p>
                <p className="ui-cite">{f.citation}</p>
                {f.fields.length > 0 && (
                  <p className="fd-fields">
                    <span className="fd-fieldslabel">What it looked at</span>
                    {f.fields.map((x) => (
                      <span key={x} className="fd-field" title={x}>{humaniseShort(x)}</span>
                    ))}
                  </p>
                )}
              </div>
            );
          })()}
        </div>
        </>
      )}
    </AppShell>
  );
}

/* Jumps straight to the Worklist step (index 1 of STEPS in app/studio/page.tsx) rather than
   wherever the studio was last left — same mechanism as app/documents/page.tsx's
   goToStudioWorklist, kept local here since /findings is a different route than /studio and
   /documents, and the studio reads its active step from the same DRAFT_KEY draft either way. */
function goToStudioWorklist() {
  try {
    const saved = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}");
    persistKV(DRAFT_KEY, JSON.stringify({ ...saved, step: 1 }));
  } catch {}
}

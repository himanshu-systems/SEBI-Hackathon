"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, Severity, ValidationResult, WorklistResult, EvidenceResult, AiStatus }
  from "@/lib/api";
import { Card, Stat, Badge, Button, Empty, Skeleton, Tone } from "@/components/ui";
import { ThemeToggle } from "@/components/ThemeToggle";
import "./shell.css";

/* ---------------------------------------------------------------------------
   Every tile on this page is computed from a live backend response — the
   validation pass, the worklist and the evidence register. Nothing is mocked.
   There is no persistence layer yet, so the dashboard loads the bundled demo
   issuer and says so in the header rather than implying a saved workspace.
   --------------------------------------------------------------------------- */

const SEV_TONE: Record<Severity, Tone> = {
  RED: "red", NEEDS_INPUT: "needs", AMBER: "amber", GREEN: "green", INFO: "neutral",
};
const SEV_LABEL: Record<Severity, string> = {
  RED: "BLOCKING", NEEDS_INPUT: "NEEDS INPUT", AMBER: "CONFIRM", GREEN: "PASSED", INFO: "NOTE",
};
const CAT_LABEL: Record<string, string> = {
  ELIGIBILITY: "Eligibility", OFFER_STRUCTURE: "Offer structure", CONSISTENCY: "Arithmetic ties",
  COMPLETENESS: "Disclosure completeness", EVIDENCE: "Evidence", EXCHANGE_REVIEW: "Exchange review",
  ADVISORY: "Advisory",
};
const SEV_ORDER: Severity[] = ["RED", "NEEDS_INPUT", "AMBER", "INFO", "GREEN"];

const NAV = [
  { href: "/dashboard", icon: "◧", label: "Overview" },
  { href: "/studio", icon: "▤", label: "The studio" },
] as const;

export default function Dashboard() {
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [val, setVal] = useState<ValidationResult | null>(null);
  const [work, setWork] = useState<WorklistResult | null>(null);
  const [ev, setEv] = useState<EvidenceResult | null>(null);
  const [issuerName, setIssuerName] = useState("");
  const [err, setErr] = useState("");
  const [filter, setFilter] = useState<Severity | "ALL">("ALL");
  const [palette, setPalette] = useState(false);

  useEffect(() => {
    let dead = false;
    (async () => {
      try {
        const demo = await api.demo();
        const issuer = demo.issuer ?? demo;
        if (dead) return;
        setIssuerName(issuer?.identity?.legalName ?? "");
        const [v, w, e, a] = await Promise.all([
          api.validate(issuer), api.worklist(issuer), api.evidence(issuer),
          api.aiStatus().catch(() => null),
        ]);
        if (dead) return;
        setVal(v); setWork(w); setEv(e); setAi(a);
      } catch (e: any) { if (!dead) setErr(String(e?.message || e)); }
    })();
    return () => { dead = true; };
  }, []);

  // ⌘K / Ctrl-K opens the palette; Esc closes it. Registered once at the shell.
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault(); setPalette((p) => !p);
      } else if (e.key === "Escape") setPalette(false);
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  const counts = val?.summary.counts;
  const blocking = counts?.RED ?? 0;
  const questions = counts?.NEEDS_INPUT ?? 0;
  const confirm = counts?.AMBER ?? 0;

  const verdictTone: Tone = blocking > 0 ? "red" : questions > 0 ? "needs"
    : confirm > 0 ? "amber" : "green";

  /* Findings grouped by category, each category ordered by severity, so the
     summary reads the way a reviewer would work through it. */
  const byCategory = useMemo(() => {
    if (!val) return [];
    const m = new Map<string, { total: number; open: number }>();
    for (const f of val.findings) {
      const e = m.get(f.category) ?? { total: 0, open: 0 };
      e.total++;
      if (f.severity !== "GREEN" && f.severity !== "INFO") e.open++;
      m.set(f.category, e);
    }
    return [...m.entries()]
      .map(([k, v]) => ({ key: k, label: CAT_LABEL[k] ?? k, ...v }))
      .sort((a, b) => b.open - a.open || b.total - a.total);
  }, [val]);

  const openFindings = useMemo(() => {
    if (!val) return [];
    const rank = (s: Severity) => SEV_ORDER.indexOf(s);
    return val.findings
      .filter((f) => (filter === "ALL" ? f.severity !== "GREEN" : f.severity === filter))
      .sort((a, b) => rank(a.severity) - rank(b.severity));
  }, [val, filter]);

  const owners = useMemo(() => {
    if (!work) return [];
    return work.groups
      .map((g) => ({
        label: g.label, internal: g.internal,
        open: g.tasks.filter((t) => t.status !== "done").length,
        total: g.tasks.length,
      }))
      .filter((g) => g.open > 0)
      .sort((a, b) => b.open - a.open);
  }, [work]);

  const loading = !val && !err;

  return (
    <div className="sh">
      <aside className="sh-side">
        <Link href="/" className="sh-brand">
          <span className="sh-mark" aria-hidden>इ</span><span>IPO Setu</span>
        </Link>
        <div className="sh-navlabel">Workspace</div>
        <nav className="sh-nav" aria-label="Sections">
          {NAV.map((n) => (
            <Link key={n.href} href={n.href}
                  aria-current={n.href === "/dashboard" ? "page" : undefined}>
              <span className="sh-navicon" aria-hidden>{n.icon}</span>
              <span>{n.label}</span>
              {n.href === "/dashboard" && work && (
                <span className="sh-navcount">{work.summary.total}</span>
              )}
            </Link>
          ))}
        </nav>
        <div className="sh-sidefoot"><ThemeToggle /></div>
      </aside>

      <div className="sh-main">
        <a className="skiplink" href="#dash-main">Skip to content</a>
        <header className="sh-top">
          <span className="sh-crumb">
            <b>{issuerName || "Loading…"}</b>
            {issuerName && " · demo issuer"}
          </span>
          <div className="sh-topright">
            <button className="sh-search" onClick={() => setPalette(true)}>
              <span aria-hidden>⌕</span> Search findings
              <span className="sh-kbd">⌘K</span>
            </button>
            {ai && <Badge tone={ai.live ? "green" : "amber"} dot>
              {ai.live ? `${ai.provider}` : "AI offline"}
            </Badge>}
          </div>
        </header>

        <main className="sh-body" id="dash-main">
          <div className="sh-head">
            <div>
              <h1>Filing readiness</h1>
              <p>
                One validation pass over the issuer, the worklist derived from it, and the
                evidence register behind the disclosures. Everything below is computed live.
              </p>
            </div>
            <div className="sh-headact">
              <Link href="/studio"><Button variant="primary">Open the studio →</Button></Link>
            </div>
          </div>

          {err && (
            <Card>
              <Empty icon="⚠" title="The backend did not answer"
                     body={`${err} — start it with: uvicorn api:app --port 8471`} />
            </Card>
          )}

          {loading && (
            <>
              <div className="sh-tiles">
                {[0, 1, 2, 3].map((i) => (
                  <div className="ui-stat t-neutral" key={i}>
                    <Skeleton w="60%" h={11} /><div style={{ height: 8 }} />
                    <Skeleton w="40%" h={26} />
                  </div>
                ))}
              </div>
              <div className="sh-cols">
                <Card title="Compliance by area"><Skeleton h={140} /></Card>
                <Card title="Who owes what"><Skeleton h={140} /></Card>
              </div>
            </>
          )}

          {val && work && ev && (
            <>
              <div className={`sh-verdict t-${verdictTone}`}>
                <div>
                  <div className="sh-verdicton">
                    {blocking > 0 ? "Not ready to file"
                      : questions > 0 ? "Answers outstanding" : "No blockers found"}
                  </div>
                  <p className="sh-verdicttext">{val.summary.verdict}</p>
                </div>
              </div>

              <div className="sh-tiles">
                <Stat tone={blocking ? "red" : "green"} label="Blocking findings"
                      value={blocking}
                      hint={blocking ? "Must clear before filing" : "Nothing blocks the filing"} />
                <Stat tone={questions ? "needs" : "green"} label="Open questions"
                      value={questions}
                      hint={`${work.summary.total} open tasks across ${owners.length} owners`} />
                <Stat tone={confirm ? "amber" : "green"} label="To confirm"
                      value={confirm} hint="Correct but unverified at draft stage" />
                <Stat tone={ev.summary.pctComplete === 100 ? "green" : "accent"}
                      label="Evidence received"
                      value={`${ev.summary.received}/${ev.summary.dueNow}`}
                      hint={`${ev.summary.pctComplete}% of what is due now` +
                            (ev.summary.later ? ` · ${ev.summary.later} more due at RHP` : "")} />
              </div>

              <div className="sh-cols wide">
                <Card title="Compliance by area"
                      subtitle={`${val.summary.total} checks ran. Open means the check did not pass outright.`}>
                  <div className="sh-meter">
                    {byCategory.map((c) => {
                      const pct = c.total ? ((c.total - c.open) / c.total) * 100 : 100;
                      return (
                        <div className={`sh-mrow t-${c.open ? "amber" : "green"}`} key={c.key}>
                          <span className="sh-mlabel">{c.label}</span>
                          <span className="sh-mval">
                            {c.total - c.open}/{c.total}
                          </span>
                          <div className="sh-mtrack">
                            <div className="sh-mfill" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </Card>

                <Card title="Who owes what"
                      subtitle="Open tasks turned around to face whoever holds the answer.">
                  {owners.length === 0
                    ? <Empty icon="✓" title="Nothing outstanding"
                             body="Every task on the worklist has been answered." />
                    : owners.map((o) => (
                        <div className="sh-owner" key={o.label}>
                          <div>
                            <div className="sh-ownername">{o.label}</div>
                            <div className="sh-ownerwhere">
                              {o.internal ? "inside the company" : "external party"}
                            </div>
                          </div>
                          <Badge tone={o.internal ? "accent" : "neutral"}>
                            {o.internal ? "internal" : "external"}
                          </Badge>
                          <span className="sh-mval">{o.open}</span>
                        </div>
                      ))}
                </Card>
              </div>

              <div style={{ marginTop: "var(--s-4)" }}>
                <Card
                  title="Findings"
                  subtitle="Every one carries the regulation or exchange criterion it comes from."
                  action={
                    <div className="sh-seg" role="group" aria-label="Filter by severity">
                      {(["ALL", ...SEV_ORDER] as const).map((s) => {
                        const n = s === "ALL"
                          ? val.findings.filter((f) => f.severity !== "GREEN").length
                          : counts?.[s] ?? 0;
                        return (
                          <button key={s} aria-pressed={filter === s}
                                  onClick={() => setFilter(s)}>
                            {s === "ALL" ? "Open" : SEV_LABEL[s]} {n}
                          </button>
                        );
                      })}
                    </div>
                  }>
                  {openFindings.length === 0
                    ? <Empty icon="✓" title="Nothing in this category"
                             body="Pick another severity to see the rest of the pass." />
                    : <div className="sh-rows">
                        {openFindings.slice(0, 40).map((f, i) => (
                          <div className={`sh-row t-${SEV_TONE[f.severity]}`} key={f.rule_id + i}>
                            <span className="sh-rowsev">{SEV_LABEL[f.severity]}</span>
                            <div>
                              <div className="sh-rowttl">{f.title}</div>
                              <p className="sh-rowmsg">{f.message}</p>
                              <p className="sh-rowcite">{f.citation}</p>
                            </div>
                            <span className="sh-rowrid">{f.rule_id}</span>
                          </div>
                        ))}
                      </div>}
                  {openFindings.length > 40 && (
                    <p style={{ marginTop: "var(--s-4)", fontSize: "var(--fs-caption)",
                                color: "var(--muted)" }}>
                      Showing 40 of {openFindings.length}. The studio lists all of them with the
                      full message and the fields each one touches.
                    </p>
                  )}
                </Card>
              </div>
            </>
          )}
        </main>
      </div>

      {palette && val && (
        <CommandPalette findings={val.findings} onClose={() => setPalette(false)} />
      )}
    </div>
  );
}

/* -------------------------------------------------------------- ⌘K palette */
function CommandPalette({ findings, onClose }:
  { findings: ValidationResult["findings"]; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => { ref.current?.focus(); }, []);

  const hits = useMemo(() => {
    const s = q.trim().toLowerCase();
    const pool = findings.filter((f) => !s
      || f.title.toLowerCase().includes(s)
      || f.rule_id.toLowerCase().includes(s)
      || f.citation.toLowerCase().includes(s));
    return pool.slice(0, 40);
  }, [q, findings]);

  useEffect(() => { setI(0); }, [q]);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setI((n) => Math.min(n + 1, hits.length - 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setI((n) => Math.max(n - 1, 0)); }
  };

  return (
    <div className="sh-scrim" onClick={onClose} role="presentation">
      <div className="sh-palette" onClick={(e) => e.stopPropagation()}
           role="dialog" aria-modal="true" aria-label="Search findings">
        <input ref={ref} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={onKey}
               placeholder="Search findings, rule IDs, citations…" />
        <div className="sh-plist">
          {hits.length === 0
            ? <p style={{ padding: "var(--s-4)", fontSize: "var(--fs-sm)", color: "var(--muted)" }}>
                No finding matches “{q}”.
              </p>
            : hits.map((f, n) => (
                <div className="sh-pitem" key={f.rule_id + n} data-active={n === i}
                     onMouseEnter={() => setI(n)}>
                  <span style={{ fontFamily: "var(--font-code)", fontSize: "var(--fs-micro)",
                                 color: `var(--${SEV_TONE[f.severity] === "neutral" ? "muted"
                                   : SEV_TONE[f.severity]})`, minWidth: 62 }}>
                    {SEV_LABEL[f.severity]}
                  </span>
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis",
                                 whiteSpace: "nowrap" }}>{f.title}</span>
                  <span className="sh-pkind">{f.rule_id}</span>
                </div>
              ))}
        </div>
      </div>
    </div>
  );
}

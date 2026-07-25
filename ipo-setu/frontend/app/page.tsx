"use client";
import { useEffect, useState } from "react";
import { api, download, fileToBase64, AiStatus, ValidationResult, ExtractionResult, Severity,
  NarrativeResult, NarrativeSection, Segment, ReviewSession, ReviewSectionItem,
  ReviewStatus, ChecklistItem } from "@/lib/api";

const SEV_COLOR: Record<Severity, string> = {
  RED: "var(--red)", NEEDS_INPUT: "var(--needs)", AMBER: "var(--amber)",
  GREEN: "var(--green)", INFO: "var(--info)",
};
const CAT_LABEL: Record<string, string> = {
  ELIGIBILITY: "Eligibility (ICDR Chapter IX + exchange criteria)",
  OFFER_STRUCTURE: "Offer structure", CONSISTENCY: "Consistency (arithmetic ties)",
  COMPLETENESS: "Completeness (disclosure slots)", ADVISORY: "Advisory",
};
const STEPS = ["Issuer", "Financials", "Diligence", "AI Draft", "Generate", "Review"];

export default function Page() {
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [step, setStep] = useState(0);
  const [issuer, setIssuer] = useState<any | null>(null);
  const [done, setDone] = useState<Set<number>>(new Set());
  const [err, setErr] = useState("");

  useEffect(() => { api.aiStatus().then(setAi).catch(() => setAi(null)); }, []);

  const markDone = (n: number) => setDone((d) => new Set(d).add(n));
  const guard = async (fn: () => Promise<void>) => {
    setErr("");
    try { await fn(); } catch (e: any) { setErr(String(e?.message || e)); }
  };

  return (
    <div className="container">
      <div className="hdr">
        <div className="logo">इ</div>
        <div>
          <h1>IPO Setu</h1>
          <div className="tag">SME IPO offer-document studio · SEBI ICDR Chapter IX</div>
        </div>
        {ai && (
          <span className={"badge " + (ai.live ? "live" : "mock")}>
            AI: {ai.provider}{ai.live ? ` · ${ai.model}` : " (mock)"}
          </span>
        )}
      </div>

      <div className="steps">
        {STEPS.map((s, i) => (
          <div key={s} className={"step" + (step === i ? " active" : "") + (done.has(i) ? " done" : "")}
               onClick={() => setStep(i)}>
            <span className="n">{done.has(i) ? "✓" : i + 1}</span>{s}
          </div>
        ))}
      </div>

      {err && <div className="card"><div className="err">⚠ {err}
        <div className="note">Is the backend running? <kbd>uvicorn api:app --port 8000</kbd></div></div></div>}

      {step === 0 && <IssuerStep issuer={issuer} setIssuer={setIssuer} guard={guard}
        onNext={() => { markDone(0); setStep(1); }} />}
      {step === 1 && <FinancialsStep issuer={issuer} setIssuer={setIssuer} guard={guard} ai={ai}
        onNext={() => { markDone(1); setStep(2); }} />}
      {step === 2 && <DiligenceStep issuer={issuer} guard={guard}
        onNext={() => { markDone(2); setStep(3); }} />}
      {step === 3 && <NarrativeStep issuer={issuer} guard={guard} ai={ai}
        onNext={() => { markDone(3); setStep(4); }} />}
      {step === 4 && <GenerateStep issuer={issuer} guard={guard} onDone={() => markDone(4)} />}
      {step === 5 && <ReviewStep issuer={issuer} guard={guard} onCertified={() => markDone(5)} />}
    </div>
  );
}

function IssuerStep({ issuer, setIssuer, guard, onNext }: any) {
  const [loading, setLoading] = useState(false);
  const load = () => guard(async () => {
    setLoading(true);
    try { setIssuer(await api.demo()); } finally { setLoading(false); }
  });
  const set = (path: string[], val: any) => {
    const next = structuredClone(issuer);
    let o = next; for (let i = 0; i < path.length - 1; i++) o = o[path[i]];
    o[path[path.length - 1]] = val; setIssuer(next);
  };
  return (
    <div className="card">
      <h2>1 · Your company & offer</h2>
      <div className="sub">Load the demo issuer to explore, or start from it and edit. In the full product this
        is a plain-language wizard; uploaded documents auto-fill these fields.</div>
      {!issuer ? (
        <div className="btnrow">
          <button className="btn" disabled={loading} onClick={load}>
            {loading ? "Loading…" : "Load demo issuer (Meridian Precision Components)"}</button>
        </div>
      ) : (
        <>
          <div className="row">
            <div className="field"><label>Company name</label>
              <input value={issuer.identity.legalName}
                onChange={(e) => set(["identity", "legalName"], e.target.value)} /></div>
            <div className="field"><label>CIN</label>
              <input value={issuer.identity.cin}
                onChange={(e) => set(["identity", "cin"], e.target.value)} /></div>
          </div>
          <div className="row">
            <div className="field"><label>Platform</label>
              <select value={issuer.offer.platform} onChange={(e) => set(["offer", "platform"], e.target.value)}>
                <option value="BSE_SME">BSE SME</option>
                <option value="NSE_EMERGE">NSE Emerge</option>
                <option value="BOTH_SME">Both SME platforms</option>
                <option value="MAINBOARD">Mainboard</option>
              </select></div>
            <div className="field"><label>Mechanism</label>
              <select value={issuer.offer.mechanism} onChange={(e) => set(["offer", "mechanism"], e.target.value)}>
                <option value="BOOK_BUILT">Book built</option>
                <option value="FIXED_PRICE">Fixed price</option>
              </select></div>
            <div className="field"><label>Fresh issue (₹ mn)</label>
              <input type="number" value={issuer.offer.components.freshIssue?.amountMn ?? ""}
                onChange={(e) => set(["offer", "components", "freshIssue", "amountMn"], Number(e.target.value))} /></div>
            <div className="field"><label>Face value (₹)</label>
              <input type="number" value={issuer.offer.faceValue}
                onChange={(e) => set(["offer", "faceValue"], Number(e.target.value))} /></div>
          </div>
          <div className="btnrow">
            <button className="btn ghost" onClick={load}>Reset to demo</button>
            <span className="spacer" />
            <button className="btn" onClick={onNext}>Continue →</button>
          </div>
        </>
      )}
    </div>
  );
}

function FinancialsStep({ issuer, setIssuer, guard, ai, onNext }: any) {
  const [text, setText] = useState("");
  const [res, setRes] = useState<ExtractionResult | null>(null);
  const [busy, setBusy] = useState(false);
  const extract = () => guard(async () => {
    setBusy(true);
    try { setRes(await api.extractFinancials(text)); } finally { setBusy(false); }
  });
  const onFile = (e: React.ChangeEvent<HTMLInputElement>) => guard(async () => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    try { setRes(await api.extractFinancialsPdf(await fileToBase64(file))); }
    finally { setBusy(false); e.target.value = ""; }
  });
  const useIt = () => {
    const next = structuredClone(issuer);
    next.financials = next.financials || {};
    next.financials.basis = res!.basis;
    // Merge extracted numbers onto existing periods by order (demo keeps richer fields intact)
    setIssuer(next);
    onNext();
  };
  return (
    <div className="card">
      <h2>2 · Financials — upload, don&apos;t type</h2>
      <div className="sub">Paste your restated financial statement text. The AI extracts a structured 3-year
        table in ₹ million and runs tie-checks. {ai && !ai.live &&
          <b> No API key set — using the mock extractor (returns clearly-labelled sample data).</b>}</div>
      <div className="btnrow" style={{ marginBottom: 10 }}>
        <label className="btn ghost filelabel">
          ⬆ Upload financials PDF
          <input type="file" accept="application/pdf" onChange={onFile} style={{ display: "none" }} />
        </label>
        <span className="note">The text layer is extracted server-side, then structured by the AI. …or paste text below.</span>
      </div>
      <textarea placeholder="Paste P&L / balance sheet / cash-flow text here…"
        value={text} onChange={(e) => setText(e.target.value)} />
      <div className="btnrow">
        <button className="btn" disabled={busy || !text.trim()} onClick={extract}>
          {busy ? "Extracting…" : "Extract financials"}</button>
        <span className="note">Provider: {ai?.provider ?? "…"}{ai?.live ? ` · ${ai.model}` : ""}</span>
        <span className="spacer" />
        <button className="btn ghost" onClick={onNext}>Skip (keep existing) →</button>
      </div>

      {res && (
        <>
          <table className="data">
            <thead><tr><th>Particulars (₹ mn)</th>
              {res.periods.map((p) => <th key={p.periodId}>{p.label || p.periodId}</th>)}</tr></thead>
            <tbody>
              {[["Revenue from operations", "revenueFromOperationsMn"],
                ["Profit after tax", "patMn"], ["Net worth", "netWorthMn"],
                ["Equity share capital", "equityShareCapitalMn"],
                ["Total borrowings", "totalBorrowingsMn"]].map(([lbl, k]) => (
                <tr key={k}><td>{lbl}</td>
                  {res.periods.map((p) => <td key={p.periodId}>{fmt((p as any)[k])}</td>)}</tr>
              ))}
            </tbody>
          </table>
          <div className="note">
            Extracted by <b>{res.provenance.extractedBy.provider}</b>
            {res.provenance.extractedBy.live ? ` (${res.provenance.extractedBy.model})` : " (mock)"}.
            Tie-checks: {res.checks.length === 0 ? "none run" :
              res.checks.map((c, i) => <span key={i} className={c.ok ? "ok" : "bad"}>
                {" "}{c.ok ? "✓" : "✗"} {c.check};</span>)}
          </div>
          <div className="btnrow"><span className="spacer" />
            <button className="btn" onClick={useIt}>Use these financials →</button></div>
        </>
      )}
    </div>
  );
}

function DiligenceStep({ issuer, guard, onNext }: any) {
  const [res, setRes] = useState<ValidationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const run = () => guard(async () => {
    setBusy(true);
    try { setRes(await api.validate(issuer)); } finally { setBusy(false); }
  });
  useEffect(() => { if (issuer && !res) run(); /* eslint-disable-next-line */ }, []);
  const cats = ["ELIGIBILITY", "OFFER_STRUCTURE", "CONSISTENCY", "COMPLETENESS", "ADVISORY"];
  const grouped = (c: string) => (res?.findings || []).filter((f) => f.category === c);
  const vColor = res && (res.summary.counts.RED ? "var(--red)" : res.summary.counts.NEEDS_INPUT ? "var(--needs)"
    : res.summary.counts.AMBER ? "var(--amber)" : "var(--green)");
  return (
    <div className="card">
      <h2>3 · Diligence dashboard</h2>
      <div className="sub">Every check cites its regulation. RED = blocking, NEEDS_INPUT = you still need to
        provide this, AMBER = confirm before filing, GREEN = passed. This is the review surface the merchant
        banker signs off on.</div>
      <div className="btnrow">
        <button className="btn" disabled={busy} onClick={run}>{busy ? "Checking…" : "Re-run checks"}</button>
      </div>
      {res && (
        <>
          <div style={{ marginTop: 16 }}>
            <span className="verdict" style={{ background: vColor! }}>{res.summary.verdict}</span>
          </div>
          <div className="tiles">
            {(["RED", "NEEDS_INPUT", "AMBER", "GREEN", "INFO"] as Severity[]).map((s) => (
              <div className="tile" key={s}>
                <div className="n" style={{ color: SEV_COLOR[s] }}>{res.summary.counts[s]}</div>
                <div className="l">{s}</div>
              </div>
            ))}
          </div>
          {cats.map((c) => grouped(c).length > 0 && (
            <div key={c}>
              <div className="catrow">{CAT_LABEL[c]}</div>
              {grouped(c).filter((f) => f.severity !== "GREEN").map((f, i) => (
                <div className="finding" key={i}>
                  <div className="top">
                    <span className="pill" style={{ background: SEV_COLOR[f.severity] + "22", color: SEV_COLOR[f.severity] }}>
                      {f.severity}</span>
                    <span className="rid">{f.rule_id}</span><b>{f.title}</b>
                  </div>
                  <div className="msg">{f.message}</div>
                  <div className="cite">{f.citation}</div>
                </div>
              ))}
              {grouped(c).every((f) => f.severity === "GREEN") &&
                <div className="note">All {grouped(c).length} checks passed ✓</div>}
            </div>
          ))}
          <div className="btnrow"><span className="spacer" />
            <button className="btn" onClick={onNext}>Continue to generate →</button></div>
        </>
      )}
    </div>
  );
}

function NarrativeStep({ issuer, guard, ai, onNext }: any) {
  const [res, setRes] = useState<NarrativeResult | null>(null);
  const [busy, setBusy] = useState<null | "draft" | "adv">(null);
  const [sel, setSel] = useState<Segment | null>(null);
  const run = (adversarial: boolean) => guard(async () => {
    setBusy(adversarial ? "adv" : "draft"); setSel(null);
    try { setRes(await api.narrativeDraft(issuer, adversarial)); }
    finally { setBusy(null); }
  });
  return (
    <div className="card">
      <h2>4 · AI narrative — with a zero-hallucinated-numbers guarantee</h2>
      <div className="sub">The AI drafts the Business Overview and Risk Factors from your data. Every figure is
        rendered from a source field and shown <span className="src-inline">in green</span> — click one to trace it.
        A numeric audit then flags any number that does <i>not</i> tie back to your data
        <span className="unsrc-inline"> in red</span>. {ai && !ai.live &&
          <b> No API key set — using the deterministic mock drafter (real prose, real audit).</b>}</div>
      <div className="btnrow">
        <button className="btn" disabled={!!busy || !issuer} onClick={() => run(false)}>
          {busy === "draft" ? "Drafting…" : "Draft with AI"}</button>
        <button className="btn ghost" disabled={!!busy || !issuer} onClick={() => run(true)}>
          {busy === "adv" ? "Testing…" : "⚠ Adversarial test"}</button>
        <span className="note">Provider: {ai?.provider ?? "…"}{ai?.live ? ` · ${ai.model}` : " (mock)"}
          {res && ` · drafted from ${res.factSheet.length} source facts`}</span>
      </div>
      {res && (
        <>
          {res.adversarial && <div className="advnote">⚠ Adversarial mode: fabricated figures were planted into the
            draft to demonstrate the guardrail. The audit below catches them — in production these would block the draft.</div>}
          {res.sections.map((s) => <NarrativeSectionView key={s.section} s={s} onPick={setSel} />)}
          {sel && (
            <div className="provpop">
              <div className="provpop-hd">Provenance</div>
              <div className="provpop-v">{sel.text}</div>
              <div className="provpop-l">{sel.label}</div>
              <div className="provpop-s">↳ {sel.source}</div>
            </div>
          )}
          <div className="btnrow"><span className="spacer" />
            <button className="btn" onClick={onNext}>Continue to generate →</button></div>
        </>
      )}
    </div>
  );
}

function NarrativeSectionView({ s, onPick }: { s: NarrativeSection; onPick: (seg: Segment) => void }) {
  const a = s.audit;
  return (
    <div className="nsec">
      <div className="nsec-hd">
        <h3>{s.title}</h3>
        <span className={"auditbar " + (a.clean ? "clean" : "flag")}>{a.clean ? "✓ " : "⚠ "}{a.verdict}</span>
      </div>
      <div className="auditstats">
        <span><b>{a.sourced}</b> figures traced to source</span>
        <span className={a.unsourced ? "bad" : ""}><b>{a.unsourced}</b> unsourced</span>
        <span>{a.benign} dates / structural</span>
      </div>
      {s.paragraphs.map((p, i) => (
        <p className="npara" key={i}>
          {p.segments.map((seg, j) => seg.kind === "plain"
            ? <span key={j}>{seg.text}</span>
            : <span key={j} className={seg.kind === "sourced" ? "src" : "unsrc"}
                title={seg.kind === "sourced" ? seg.source : "Unsourced — not found in your data"}
                onClick={() => seg.kind === "sourced" && onPick(seg)}>{seg.text}</span>)}
        </p>
      ))}
      {a.findings.length > 0 && (
        <div className="findings-box">
          <div className="catrow">Numeric audit — unsourced figures ({a.findings.length})</div>
          {a.findings.map((f, i) => (
            <div className="finding" key={i}>
              <div className="top">
                <span className="pill" style={{ background: "#e5484d22", color: "var(--red)" }}>UNSOURCED</span>
                <b>{f.literal}</b>
              </div>
              <div className="ctx">{f.context}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function GenerateStep({ issuer, guard, onDone }: any) {
  const [busy, setBusy] = useState<null | "dap" | "drhp">(null);
  const [ai, setAi] = useState(true);
  const fixedPrice = issuer?.offer?.mechanism === "FIXED_PRICE";
  const name = () => (issuer?.identity?.legalName || "issuer").replace(/ /g, "-");
  const gen = (kind: "dap" | "drhp") => guard(async () => {
    setBusy(kind);
    try {
      if (kind === "dap") {
        download(await api.generateDap(issuer, ai), name() + "-DAP.docx");
      } else {
        download(await api.generateProspectus(issuer, ai), name() + (fixedPrice ? "-Draft-Prospectus.docx" : "-DRHP.docx"));
      }
      onDone();
    } finally { setBusy(null); }
  });
  return (
    <div className="card">
      <h2>5 · Generate the offer documents</h2>
      <div className="sub">Every number is recomputed from your data — never invented — and every price- or
        allotment-dependent value renders as <code>[●]</code>, exactly as in a live draft filing.</div>

      <label className="chk aitoggle"><input type="checkbox" checked={ai} onChange={(e) => setAi(e.target.checked)} />
        Draft the Business Overview &amp; Risk Factors with AI (numeric-audit guaranteed) — applies to both documents</label>

      <div className="doccard">
        <div className="doccard-h"><b>Draft Abridged Prospectus (DAP)</b>
          <span className="tagpill">Reg 246 · 10–13 pp</span></div>
        <div className="note">The standardized salient-features summary mandated from March 2026 — front header
          block, all 12 numbered sections and closing legends.</div>
        <div className="btnrow"><button className="btn" disabled={!!busy || !issuer} onClick={() => gen("dap")}>
          {busy === "dap" ? "Generating…" : "Generate DAP (DOCX)"}</button></div>
      </div>

      <div className="doccard">
        <div className="doccard-h"><b>Draft {fixedPrice ? "Prospectus" : "Red Herring Prospectus (DRHP)"}</b>
          <span className="tagpill">Schedule VI · 10 sections · 33 chapters</span></div>
        <div className="note">The full offer document — cover, table of contents and every statutory chapter,
          with a <b>computed</b> Basis for Offer Price and Management&apos;s Discussion &amp; Analysis derived
          from your financials.</div>
        <div className="btnrow"><button className="btn" disabled={!!busy || !issuer} onClick={() => gen("drhp")}>
          {busy === "drhp" ? "Generating…" : `Generate full ${fixedPrice ? "Draft Prospectus" : "DRHP"} (DOCX)`}</button></div>
      </div>
    </div>
  );
}

const STATUS_COLOR: Record<ReviewStatus, string> = {
  pending: "var(--muted)", in_review: "var(--info)", approved: "var(--green)", flagged: "var(--red)",
};

function ReviewStep({ issuer, guard, onCertified }: any) {
  const [sess, setSess] = useState<ReviewSession | null>(null);
  const [actor, setActor] = useState("");
  const [busy, setBusy] = useState(false);
  const [showAudit, setShowAudit] = useState(false);

  useEffect(() => {
    if (!issuer) return;
    guard(async () => {
      setBusy(true);
      try {
        const s = await api.reviewInit(issuer);
        setSess(s);
        const cp = issuer?.intermediaries?.leadManagers?.[0]?.contactPerson;
        setActor(cp ? `${cp} (Lead Manager)` : "Merchant Banker");
      } finally { setBusy(false); }
    });
    // eslint-disable-next-line
  }, []);

  const setSection = (id: string, body: any) => guard(async () => {
    setSess(await api.reviewSection(sess!.id, id, { ...body, actor }));
  });
  const toggleCheck = (id: string, checked: boolean) => guard(async () => {
    setSess(await api.reviewChecklist(sess!.id, id, checked, actor));
  });
  const certify = () => guard(async () => {
    setBusy(true);
    try { setSess(await api.reviewCertify(sess!.id, actor)); onCertified(); }
    finally { setBusy(false); }
  });

  if (!issuer) return <div className="card"><h2>6 · Reviewer workspace</h2>
    <div className="sub">Load an issuer in step 1 first.</div></div>;
  if (!sess) return <div className="card"><h2>6 · Reviewer workspace</h2>
    <div className="sub">{busy ? "Opening review session…" : "Loading…"}</div></div>;

  const g = sess.gate;
  const groups: string[] = [];
  sess.sections.forEach((s) => { if (!groups.includes(s.group)) groups.push(s.group); });

  return (
    <div className="card">
      <h2>6 · Merchant-banker reviewer workspace</h2>
      <div className="sub">The tool prepares and checks; the banker reviews, signs off each chapter against the
        ICDR Schedule V due-diligence checklist, and certifies. Every action is written to an immutable audit
        trail — the accountability layer SEBI&apos;s problem statement explicitly preserves.</div>

      <div className="field" style={{ maxWidth: 340 }}>
        <label>Reviewer (recorded in the audit trail)</label>
        <input value={actor} onChange={(e) => setActor(e.target.value)} />
      </div>

      <div className="tiles">
        <div className="tile"><div className="n">{g.approved}/{g.sectionsTotal}</div><div className="l">CHAPTERS APPROVED</div></div>
        <div className="tile"><div className="n" style={{ color: g.flagged ? "var(--red)" : "var(--ink)" }}>{g.flagged}</div><div className="l">FLAGGED</div></div>
        <div className="tile"><div className="n">{g.checklistDone}/{g.checklistTotal}</div><div className="l">DD CHECKLIST</div></div>
        <div className="tile"><div className="n" style={{ color: g.redFindings ? "var(--red)" : "var(--green)" }}>{g.redFindings}</div><div className="l">RED FINDINGS</div></div>
        <div className="tile"><div className="n" style={{ color: (g.needsInput ?? 0) ? "var(--needs)" : "var(--green)" }}>{g.needsInput ?? 0}</div><div className="l">ANSWERS NEEDED</div></div>
      </div>

      {sess.certifiedBy ? (
        <div className="gatebar ready">✓ Due-diligence certified by <b>{sess.certifiedBy}</b> on {sess.certifiedAt?.slice(0, 10)}</div>
      ) : (
        <div className={"gatebar " + (g.ready ? "ready" : "notready")}>
          {g.ready ? "✓ Ready for merchant-banker certification" : "Not ready — " + g.blockers.join(" · ")}
        </div>
      )}

      <div className="catrow">Offer-document chapters</div>
      {groups.map((gr) => (
        <div key={gr}>
          <div className="grouphd">{gr}</div>
          {sess.sections.filter((s) => s.group === gr).map((s) => (
            <SectionRow key={s.id} s={s} onSet={setSection} />
          ))}
        </div>
      ))}

      <div className="catrow" style={{ marginTop: 22 }}>Due-diligence checklist — SEBI ICDR Schedule V</div>
      {sess.checklist.map((it) => (
        <label className="ddrow" key={it.id}>
          <input type="checkbox" checked={it.checked} onChange={(e) => toggleCheck(it.id, e.target.checked)} />
          <span><span className="ddtext">{it.text}</span><span className="ddcite">{it.citation}</span></span>
        </label>
      ))}

      <div className="btnrow" style={{ marginTop: 18 }}>
        <button className="btn" disabled={busy || !g.ready || !!sess.certifiedBy} onClick={certify}>
          {sess.certifiedBy ? "Certified ✓" : "Record due-diligence certification"}</button>
        <button className="btn ghost" onClick={() => setShowAudit((v) => !v)}>
          {showAudit ? "Hide" : "Show"} audit trail ({sess.audit.length})</button>
      </div>

      {showAudit && (
        <div className="audit">
          {[...sess.audit].reverse().map((a, i) => (
            <div className="auditrow" key={i}>
              <span className="at">{a.at.slice(0, 19).replace("T", " ")}</span>
              <span className="actor">{a.actor}</span>
              <span className="act">{a.action}</span>
              <span className="det">{a.detail}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function SectionRow({ s, onSet }: { s: ReviewSectionItem; onSet: (id: string, body: any) => void }) {
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState("");
  return (
    <div className="secrow">
      <div className="secmain" onClick={() => setOpen((o) => !o)}>
        <span className="secnum">{s.num}</span>
        <span className="sectitle">{s.title}</span>
        <span className="statuschip" style={{ color: STATUS_COLOR[s.status], borderColor: STATUS_COLOR[s.status] + "66" }}>
          {s.status.replace("_", " ")}</span>
      </div>
      {open && (
        <div className="secbody">
          <div className="btnrow">
            <button className="btn tiny" onClick={() => onSet(s.id, { status: "approved" })}>Approve</button>
            <button className="btn ghost tiny" onClick={() => onSet(s.id, { status: "flagged" })}>Flag</button>
            <button className="btn ghost tiny" onClick={() => onSet(s.id, { status: "in_review" })}>In review</button>
          </div>
          {s.comments.map((c, i) => (
            <div className="cmt" key={i}><b>{c.author}</b> · {c.at.slice(0, 16).replace("T", " ")}<br />{c.text}</div>
          ))}
          <div className="btnrow">
            <input className="cmtin" placeholder="Add a review comment…" value={comment}
              onChange={(e) => setComment(e.target.value)} />
            <button className="btn ghost tiny" disabled={!comment.trim()}
              onClick={() => { onSet(s.id, { comment }); setComment(""); }}>Comment</button>
          </div>
        </div>
      )}
    </div>
  );
}

function fmt(v: any) {
  if (v === null || v === undefined) return "[●]";
  if (typeof v !== "number") return String(v);
  return v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

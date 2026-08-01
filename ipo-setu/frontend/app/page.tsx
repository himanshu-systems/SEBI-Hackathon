"use client";
import { useEffect, useState } from "react";
import { api, download, fileToBase64, AiStatus, ValidationResult, ExtractionResult, Severity,
  NarrativeResult, NarrativeSection, Segment, ReviewSession, ReviewSectionItem,
  ReviewStatus, ChecklistItem, EvidenceResult, EvidenceItem, EvidenceKind,
  EvidenceRecord, EvidenceStatus, ExtractorKind, ExtractionFragment,
  WorklistResult, WorkTask } from "@/lib/api";

const SEV_COLOR: Record<Severity, string> = {
  RED: "var(--red)", NEEDS_INPUT: "var(--needs)", AMBER: "var(--amber)",
  GREEN: "var(--green)", INFO: "var(--info)",
};
const CAT_LABEL: Record<string, string> = {
  ELIGIBILITY: "Eligibility (ICDR Chapter IX + exchange criteria)",
  OFFER_STRUCTURE: "Offer structure", CONSISTENCY: "Consistency (arithmetic ties)",
  COMPLETENESS: "Completeness (disclosure slots)",
  EVIDENCE: "Evidence (certificates, consents & agreements backing the disclosures)",
  EXCHANGE_REVIEW: "Exchange review — what BSE/NSE actually send observations on",
  ADVISORY: "Advisory",
};
const STEPS = ["Issuer", "Worklist", "Financials", "Documents", "Diligence", "AI Draft", "Generate", "Review"];

const TASK_KIND: Record<string, { label: string; hint: string }> = {
  collect: { label: "Fetch", hint: "A document that already exists somewhere" },
  provide: { label: "Enter", hint: "Details to key in from your records" },
  write: { label: "Write", hint: "Narrative only you can write" },
};

const EV_KIND_LABEL: Record<string, string> = {
  document: "Documents you already have",
  certificate: "Certificates from your professionals",
  consent: "Consents to be named in the document",
  agreement: "Agreements to be executed for the offer",
};
const EV_STATUS_LABEL: Record<string, string> = {
  not_started: "Not started", requested: "Requested", received: "Received",
  not_applicable: "Not applicable",
};
const EV_STATUS_COLOR: Record<string, string> = {
  not_started: "var(--needs)", requested: "var(--amber)",
  received: "var(--green)", not_applicable: "var(--muted)",
};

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
      {step === 1 && <WorklistStep issuer={issuer} guard={guard}
        onNext={() => { markDone(1); setStep(2); }} />}
      {step === 2 && <FinancialsStep issuer={issuer} setIssuer={setIssuer} guard={guard} ai={ai}
        onNext={() => { markDone(2); setStep(3); }} />}
      {step === 3 && <DocumentsStep issuer={issuer} setIssuer={setIssuer} guard={guard}
        onNext={() => { markDone(3); setStep(4); }} />}
      {step === 4 && <DiligenceStep issuer={issuer} guard={guard}
        onNext={() => { markDone(4); setStep(5); }} />}
      {step === 5 && <NarrativeStep issuer={issuer} guard={guard} ai={ai}
        onNext={() => { markDone(5); setStep(6); }} />}
      {step === 6 && <GenerateStep issuer={issuer} guard={guard} onDone={() => markDone(6)} />}
      {step === 7 && <ReviewStep issuer={issuer} guard={guard} onCertified={() => markDone(7)} />}
    </div>
  );
}

function IssuerStep({ issuer, setIssuer, guard, onNext }: any) {
  const [loading, setLoading] = useState<null | "demo" | "blank">(null);
  const load = () => guard(async () => {
    setLoading("demo");
    try { setIssuer(await api.demo()); } finally { setLoading(null); }
  });
  // Starting from the demo means every disclosure you do not edit is inherited from a company
  // that does not exist. This is the path that starts from yours.
  const startBlank = () => guard(async () => {
    setLoading("blank");
    try { setIssuer(await api.blank()); } finally { setLoading(null); }
  });
  // Creates missing intermediate objects, so newly-added disclosure groups can be edited on an
  // issuer payload that predates them (the demo data need not already carry every key).
  const set = (path: string[], val: any) => {
    const next = structuredClone(issuer);
    let o = next;
    for (let i = 0; i < path.length - 1; i++) {
      if (o[path[i]] === null || typeof o[path[i]] !== "object") o[path[i]] = {};
      o = o[path[i]];
    }
    o[path[path.length - 1]] = val; setIssuer(next);
  };
  return (
    <div className="card">
      <h2>1 · Your company & offer</h2>
      <div className="sub">Load the demo issuer to explore, or start from it and edit. In the full product this
        is a plain-language wizard; uploaded documents auto-fill these fields.</div>
      {!issuer ? (
        <>
          <div className="btnrow">
            <button className="btn" disabled={!!loading} onClick={startBlank}>
              {loading === "blank" ? "Starting…" : "Start a new company"}</button>
            <button className="btn ghost" disabled={!!loading} onClick={load}>
              {loading === "demo" ? "Loading…" : "Load demo issuer (Meridian Precision Components)"}</button>
          </div>
          <div className="note">
            Starting new gives you an empty issuer: nothing is asserted about your company, every
            disclosure renders as <code>[●]</code>, and the diligence dashboard lists exactly what is
            still needed. The demo is a fictional issuer for exploring the output — anything you do
            not edit stays Meridian&apos;s.
          </div>
        </>
      ) : (
        <>
          <div className="row">
            <div className="field"><label>Company name</label>
              <input value={issuer.identity.legalName ?? ""}
                onChange={(e) => set(["identity", "legalName"], e.target.value)} /></div>
            <div className="field"><label>CIN</label>
              <input value={issuer.identity.cin ?? ""}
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
              <input type="number" value={issuer.offer.faceValue ?? ""}
                onChange={(e) => set(["offer", "faceValue"], Number(e.target.value))} /></div>
          </div>
          <div className="row">
            <div className="field"><label>Prior entity type</label>
              <select value={issuer.identity.priorEntityType || "none"} onChange={(e) => set(["identity", "priorEntityType"], e.target.value)}>
                <option value="none">None</option>
                <option value="proprietorship">Proprietorship</option>
                <option value="partnership">Partnership</option>
                <option value="llp">LLP</option>
              </select></div>
            <div className="field"><label>Conversion Date</label>
              <input type="date" value={issuer.identity.conversionFromPriorEntityDate || ""}
                onChange={(e) => set(["identity", "conversionFromPriorEntityDate"], e.target.value || null)} /></div>
          </div>
          <SebiDisclosures issuer={issuer} set={set} setIssuer={setIssuer} />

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

/* ── Tri-state control ────────────────────────────────────────────────────────
   A withheld declaration is a *question*, not a "no". Keeping "Not answered yet"
   representable is what lets the validator say NEEDS_INPUT instead of GREEN, and
   the generated document render [●] instead of asserting a clean record.        */
function Tri({ label, value, onChange, id }: {
  label: string; value: boolean | null | undefined;
  onChange: (v: boolean | null) => void; id?: string;
}) {
  const v = value === null || value === undefined ? "" : value ? "yes" : "no";
  const fid = id || "tri-" + label.replace(/\W+/g, "-").toLowerCase();
  return (
    <div className="field">
      <label htmlFor={fid}>{label}</label>
      <select id={fid} value={v} onChange={(e) =>
        onChange(e.target.value === "" ? null : e.target.value === "yes")}>
        <option value="">Not answered yet</option>
        <option value="no">No</option>
        <option value="yes">Yes</option>
      </select>
    </div>
  );
}

const DECLARATIONS: [string, string][] = [
  ["promoterGroupWilfulDefaulter", "Any promoter group member a wilful defaulter / fraudulent borrower?"],
  ["promoterGroupFugitiveEO", "Any promoter group member a fugitive economic offender?"],
  ["promoterGroupDebarredBySebi", "Any promoter group member debarred by SEBI?"],
  ["promoterDirectorOfDebarredCompany", "Any promoter/director also of a debarred company?"],
];

function SebiDisclosures({ issuer, set, setIssuer }: any) {
  const [open, setOpen] = useState(false);
  const decl = issuer.legal?.regulatoryDeclarations || {};
  const fees = issuer.objects?.merchantBankerFees || {};
  const parts = ["fixedFeeMn", "successFeeMn", "otherFeeMn"]
    .map((k) => Number(fees[k] ?? 0)).reduce((a, b) => a + b, 0);
  const stated = fees.totalFeeMn;
  const feeMismatch = stated != null && Math.abs(Number(stated) - parts) > 0.005;

  return (
    <>
      <div className="btnrow" style={{ marginTop: 4 }}>
        <button className="btn ghost tiny" onClick={() => setOpen((o: boolean) => !o)}>
          {open ? "▾" : "▸"} SEBI 2025 disclosures — declarations, banker fees, EPF/ESIC
        </button>
        <span className="note" style={{ marginTop: 0 }}>
          Leave anything unknown as “Not answered yet” — the diligence dashboard will ask for it rather
          than pass it silently.
        </span>
      </div>

      {open && (
        <div className="subcard">
          <div className="catrow">Regulation 228 declarations — promoter group</div>
          <div className="row">
            {DECLARATIONS.map(([key, label]) => (
              <Tri key={key} id={"decl-" + key} label={label} value={decl[key]}
                onChange={(v) => set(["legal", "regulatoryDeclarations", key], v)} />
            ))}
          </div>
          <div className="row">
            <Tri label="All convertible securities converted before filing? (ESOPs excepted)"
              value={issuer.capitalStructure?.allConvertiblesConverted}
              onChange={(v) => set(["capitalStructure", "allConvertiblesConverted"], v)} />
            <div className="field"><label>Date of last complete promoter change / &gt;50% acquisition</label>
              <input type="date" value={decl.promoterChangeDate || ""}
                onChange={(e) => set(["legal", "regulatoryDeclarations", "promoterChangeDate"],
                  e.target.value || null)} /></div>
            <div className="field"><label>Minimum application lots</label>
              <input type="number" min={2} value={issuer.offer?.minimumApplicationLots ?? ""}
                onChange={(e) => set(["offer", "minimumApplicationLots"],
                  e.target.value === "" ? null : Number(e.target.value))} /></div>
          </div>

          <div className="catrow">Merchant banker fees — disclosed in Objects of the Offer</div>
          <div className="row">
            {[["fixedFeeMn", "Fixed fee (₹ mn)"], ["successFeeMn", "Success fee (₹ mn)"],
              ["otherFeeMn", "Other fees (₹ mn)"], ["totalFeeMn", "Total fee (₹ mn)"]].map(([k, lbl]) => (
              <div className="field" key={k}><label htmlFor={"fee-" + k}>{lbl}</label>
                <input id={"fee-" + k} type="number" step="0.01" value={fees[k] ?? ""}
                  onChange={(e) => set(["objects", "merchantBankerFees", k],
                    e.target.value === "" ? null : Number(e.target.value))} /></div>
            ))}
          </div>
          <div className="field">
            <label htmlFor="fee-basis">Basis of the fee (engagement letter reference, inclusions/exclusions)</label>
            <input id="fee-basis" value={fees.feeDescription || ""}
              onChange={(e) => set(["objects", "merchantBankerFees", "feeDescription"], e.target.value)} />
          </div>
          <div className="note" style={{ marginTop: 0 }}>
            {feeMismatch
              ? <span className="bad">⚠ Components sum to ₹ {parts.toFixed(2)} mn but the stated total is
                  ₹ {Number(stated).toFixed(2)} mn — these must tie before filing.</span>
              : <>Components sum to <b>₹ {parts.toFixed(2)} mn</b>
                  {stated != null && <span className="ok"> ✓ ties to the stated total</span>}.</>}
          </div>

          <MonthlyDuesEditor issuer={issuer} setIssuer={setIssuer} set={set} />
        </div>
      )}
    </>
  );
}

const MONTH_NAMES = ["April", "May", "June", "July", "August", "September",
  "October", "November", "December", "January", "February", "March"];

/* Month-by-month EPF/ESIC contributions. Rendered as tables in "Our Business" and
   reviewed by the exchange, so the editor has to make a 36-row year cheap to enter. */
function MonthlyDuesEditor({ issuer, setIssuer, set }: any) {
  const [fy, setFy] = useState("FY2026");
  const details = issuer.business?.epfEsicDetails || {};

  const rows = (key: string): any[] => details[key] || [];

  const write = (key: string, next: any[]) =>
    set(["business", "epfEsicDetails", key], next);

  const addYear = (key: string) => {
    const year = Number(fy.replace(/\D/g, ""));
    if (!year) return;
    const made = MONTH_NAMES.map((m, i) => ({
      period: fy, month: `${m} ${i < 9 ? year - 1 : year}`,
      employeesRegistered: null, amountDepositedRs: null, delayInDays: 0,
    }));
    write(key, [...rows(key), ...made]);
  };

  const editCell = (key: string, i: number, field: string, raw: string) => {
    const next = structuredClone(rows(key));
    next[i][field] = field === "month" || field === "period"
      ? raw : raw === "" ? null : Number(raw);
    write(key, next);
  };

  const removeRow = (key: string, i: number) =>
    write(key, rows(key).filter((_: any, j: number) => j !== i));

  return (
    <>
      <div className="catrow">EPF &amp; ESIC — month-wise contributions</div>
      <div className="row">
        <Tri label="Registered under the EPF Act?" value={details.epfRegistered}
          onChange={(v) => set(["business", "epfEsicDetails", "epfRegistered"], v)} />
        <Tri label="Registered under the ESI Act?" value={details.esicRegistered}
          onChange={(v) => set(["business", "epfEsicDetails", "esicRegistered"], v)} />
        <div className="field"><label>Financial year to add</label>
          <input value={fy} onChange={(e) => setFy(e.target.value)} placeholder="FY2026" /></div>
      </div>

      {([["epfMonthlyData", "EPF"], ["esicMonthlyData", "ESIC"]] as [string, string][]).map(([key, lbl]) => (
        <div key={key}>
          <div className="btnrow">
            <b style={{ fontSize: 13 }}>{lbl}</b>
            <span className="note" style={{ marginTop: 0 }}>{rows(key).length} month(s) recorded</span>
            <span className="spacer" />
            <button className="btn ghost tiny" onClick={() => addYear(key)}>+ Add 12 months for {fy}</button>
            <button className="btn ghost tiny" onClick={() => write(key, [...rows(key),
              { period: fy, month: "", employeesRegistered: null, amountDepositedRs: null, delayInDays: 0 }])}>
              + Add one month</button>
            {rows(key).length > 0 &&
              <button className="btn ghost tiny" onClick={() => write(key, [])}>Clear</button>}
          </div>
          {rows(key).length > 0 && (
            <div className="scrollbox">
              <table className="data">
                <thead><tr><th>Month</th><th>FY</th><th>Employees</th>
                  <th>Amount deposited (₹)</th><th>Delay (days)</th><th /></tr></thead>
                <tbody>
                  {rows(key).map((r: any, i: number) => (
                    <tr key={i}>
                      <td><input className="cell" value={r.month || ""}
                        onChange={(e) => editCell(key, i, "month", e.target.value)} /></td>
                      <td><input className="cell" value={r.period || ""}
                        onChange={(e) => editCell(key, i, "period", e.target.value)} /></td>
                      <td><input className="cell" type="number" value={r.employeesRegistered ?? ""}
                        onChange={(e) => editCell(key, i, "employeesRegistered", e.target.value)} /></td>
                      <td><input className="cell" type="number" step="0.01" value={r.amountDepositedRs ?? ""}
                        onChange={(e) => editCell(key, i, "amountDepositedRs", e.target.value)} /></td>
                      <td><input className="cell" type="number" value={r.delayInDays ?? ""}
                        onChange={(e) => editCell(key, i, "delayInDays", e.target.value)} /></td>
                      <td><button className="btn ghost tiny" onClick={() => removeRow(key, i)}>✕</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ))}
      <div className="note">
        Any month left blank renders as <code>[●]</code> in the offer document rather than as a zero
        contribution. Late deposits are disclosed, not hidden — record the delay in days.
      </div>
    </>
  );
}

/* ── Your worklist ────────────────────────────────────────────────────────────
   The diligence report, turned around. Same findings, same evidence catalogue —
   but grouped by who in the company actually holds each thing, naming the document
   it comes out of, and separating "fetch a file" from "write something". Items not
   yet due for the draft are excluded upstream, so nobody is chased early.        */
function WorklistStep({ issuer, guard, onNext }: any) {
  const [res, setRes] = useState<WorklistResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [only, setOnly] = useState<"all" | "internal">("all");

  const load = () => guard(async () => {
    setBusy(true);
    try { setRes(await api.worklist(issuer)); } finally { setBusy(false); }
  });
  useEffect(() => { if (issuer && !res) load(); /* eslint-disable-next-line */ }, []);

  if (!issuer) return <div className="card"><h2>2 · Your worklist</h2>
    <div className="sub">Load or start an issuer in step 1 first.</div></div>;

  const s = res?.summary;
  const groups = (res?.groups || []).filter((g) => only === "all" || g.internal);

  return (
    <div className="card">
      <h2>2 · Your worklist</h2>
      <div className="sub">Everything still needed for the draft, addressed to whoever in your
        company actually holds it. Most of it already exists as a document — you are fetching, not
        authoring. Anything that only falls due later, with the RHP, is deliberately left off this
        list. The count can rise as you supply detail — once your accounts are in, the checks can
        ask specific questions they could not ask before.</div>

      {s && (
        <>
          <div className="tiles">
            <div className="tile"><div className="n" style={{ color: "var(--green)" }}>{s.done}</div><div className="l">ALREADY DONE</div></div>
            <div className="tile"><div className="n">{s.total}</div><div className="l">STILL TO DO</div></div>
            <div className="tile"><div className="n" style={{ color: "var(--info)" }}>{s.collect}</div><div className="l">FETCH A DOCUMENT</div></div>
            <div className="tile"><div className="n" style={{ color: "var(--amber)" }}>{s.provide}</div><div className="l">ENTER DETAILS</div></div>
            <div className="tile"><div className="n" style={{ color: "var(--needs)" }}>{s.write}</div><div className="l">WRITE</div></div>
            <div className="tile"><div className="n">{s.yourTeam}</div><div className="l">YOUR TEAM</div></div>
            <div className="tile"><div className="n">{s.outsideParties}</div><div className="l">OUTSIDE PARTIES</div></div>
          </div>
          <div className="btnrow">
            <button className={"btn" + (only === "all" ? "" : " ghost")} onClick={() => setOnly("all")}>
              Everyone</button>
            <button className={"btn" + (only === "internal" ? "" : " ghost")} onClick={() => setOnly("internal")}>
              Only your team</button>
            <button className="btn ghost" disabled={busy} onClick={load}>{busy ? "Checking…" : "Re-check"}</button>
          </div>
        </>
      )}

      {groups.map((g) => (
        <div key={g.owner}>
          <div className="catrow">{g.label} — {g.tasks.length}
            {!g.internal && <span className="note" style={{ marginTop: 0 }}> · outside your company</span>}</div>
          {g.tasks.map((t) => (
            <div className="secrow" key={t.id}>
              <div className="secmain" style={{ cursor: "default" }}>
                <span className="statuschip" style={{
                  color: t.kind === "write" ? "var(--needs)" : t.kind === "provide"
                    ? "var(--amber)" : "var(--info)",
                  borderColor: "var(--line)",
                }} title={TASK_KIND[t.kind]?.hint}>{TASK_KIND[t.kind]?.label}</span>
                <span className="sectitle">{t.title}</span>
              </div>
              <div className="secbody" style={{ paddingTop: 0 }}>
                <div className="note" style={{ marginTop: 0 }}>
                  {t.how}
                  {t.supports && t.supports.length > 0 &&
                    <> · Needed for: {t.supports.join(" · ")}</>}
                </div>
              </div>
            </div>
          ))}
        </div>
      ))}

      {res && res.summary.total === 0 && (
        <div className="note">Nothing outstanding for the draft filing. Everything else falls due
          later, with the RHP.</div>
      )}

      <div className="btnrow"><span className="spacer" />
        <button className="btn" onClick={onNext}>Continue →</button></div>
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
      <h2>3 · Financials — upload, don&apos;t type</h2>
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

/* ── Document-first intake ────────────────────────────────────────────────────
   A draft offer document is an assembly: every disclosure is expected to trace to a
   certificate, a consent, an executed agreement or a source document. This step shows
   the promoter that register — what they already hold, what a professional must sign,
   and which chapter each item supports — so the missing evidence is visible as work,
   not discovered as an exchange observation.                                        */
function DocumentsStep({ issuer, setIssuer, guard, onNext }: any) {
  const [res, setRes] = useState<EvidenceResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<"all" | "outstanding">("outstanding");
  const [kinds, setKinds] = useState<ExtractorKind[]>([]);
  const [note, setNote] = useState<string>("");

  const load = () => guard(async () => {
    setBusy(true);
    try { setRes(await api.evidence(issuer)); } finally { setBusy(false); }
  });
  useEffect(() => { if (issuer && !res) load(); /* eslint-disable-next-line */ }, []);
  useEffect(() => { api.extractKinds().then((r) => setKinds(r.kinds)).catch(() => setKinds([])); }, []);

  // evidence id -> the extractor that reads that document
  const extractorFor = (id: string) => kinds.find((k) => k.evidenceId === id);

  /* Upload a source document, read it, merge what it yields into the model, and mark the
     evidence received in one action. Every merged key records where it came from in
     meta.fieldProvenance, so the reviewer can trace any figure back to the document. */
  const ingest = (item: EvidenceItem, file: File) => guard(async () => {
    const k = extractorFor(item.id);
    if (!k) return;
    setBusy(true); setNote("");
    try {
      const frag: ExtractionFragment = await api.extract(k.kind, { pdfBase64: await fileToBase64(file) });
      const next = structuredClone(issuer);
      next[k.group] = next[k.group] || {};
      next.meta = next.meta || {}; next.meta.fieldProvenance = next.meta.fieldProvenance || {};
      const skip = new Set(["kind", "group", "provenance", "checks"]);
      const merged: string[] = [];
      for (const [key, val] of Object.entries(frag)) {
        if (skip.has(key) || val === null || val === undefined) continue;
        next[k.group][key] = val;
        next.meta.fieldProvenance[`${k.group}.${key}`] = {
          source: "upload", documentRef: item.id, approvedAt: new Date().toISOString(),
        };
        merged.push(key);
      }
      const bucket = item.kind + "s";
      next.evidence = next.evidence || {}; next.evidence[bucket] = next.evidence[bucket] || [];
      const arr = next.evidence[bucket];
      const i = arr.findIndex((r: any) => r?.id === item.id);
      const rec = { id: item.id, status: "received", reference: file.name };
      if (i === -1) arr.push(rec); else arr[i] = { ...arr[i], ...rec };
      setIssuer(next);
      setRes(await api.evidence(next));
      const bad = (frag.checks || []).filter((c) => !c.ok);
      setNote(`Read ${file.name} → ${k.group}: ${merged.join(", ") || "nothing extracted"}. `
        + (bad.length ? `${bad.length} check(s) need attention: ${bad.map((c) => c.check).join("; ")}.`
                      : `${(frag.checks || []).length} check(s) passed.`)
        + ` Extracted by ${frag.provenance.extractedBy.provider}`
        + (frag.provenance.extractedBy.live ? "." : " (mock — no API key set)."));
    } finally { setBusy(false); }
  });

  if (!issuer) return <div className="card"><h2>4 · Documents &amp; evidence</h2>
    <div className="sub">Load an issuer in step 1 first.</div></div>;

  // Writes into issuer.evidence.<bucket>[], creating the entry if this is its first record.
  const setItem = (item: EvidenceItem, patch: EvidenceRecord) => {
    const next = structuredClone(issuer);
    next.evidence = next.evidence || {};
    const bucket = item.kind + "s";
    next.evidence[bucket] = next.evidence[bucket] || [];
    const arr = next.evidence[bucket];
    const i = arr.findIndex((r: any) => r?.id === item.id);
    if (i === -1) arr.push({ id: item.id, ...patch });
    else arr[i] = { ...arr[i], ...patch };
    setIssuer(next);
    guard(async () => setRes(await api.evidence(next)));
  };

  const s = res?.summary;
  const items = (res?.items || []).filter((i) => i.applicable);
  const shown = filter === "all" ? items : items.filter((i) => i.status !== "received");

  return (
    <div className="card">
      <h2>4 · Documents &amp; evidence</h2>
      <div className="sub">Every figure and statement in the offer document has to be backed by
        something — a certificate, a consent, an executed agreement, or a document you already hold.
        The exchange&apos;s observations are largely about disclosures that are not. Start from what you
        have; the rest is a list of requests to named professionals.</div>

      {s && (
        <>
          <div className="tiles">
            <div className="tile"><div className="n">{s.pctComplete}%</div><div className="l">EVIDENCE COVERAGE</div></div>
            <div className="tile"><div className="n" style={{ color: "var(--green)" }}>{s.received}</div><div className="l">RECEIVED</div></div>
            <div className="tile"><div className="n" style={{ color: "var(--amber)" }}>{s.requested}</div><div className="l">REQUESTED</div></div>
            <div className="tile"><div className="n" style={{ color: "var(--needs)" }}>{s.outstanding}</div><div className="l">NOT STARTED</div></div>
            <div className="tile"><div className="n">{s.total - s.applicable}</div><div className="l">NOT APPLICABLE</div></div>
          </div>
          <div className="btnrow">
            <button className={"btn" + (filter === "outstanding" ? "" : " ghost")}
              onClick={() => setFilter("outstanding")}>Outstanding only</button>
            <button className={"btn" + (filter === "all" ? "" : " ghost")}
              onClick={() => setFilter("all")}>Show all {items.length}</button>
            <button className="btn ghost" disabled={busy} onClick={load}>{busy ? "Checking…" : "Re-check"}</button>
          </div>
        </>
      )}

      {(["document", "certificate", "consent", "agreement"] as EvidenceKind[]).map((kind) => {
        const group = shown.filter((i) => i.kind === kind);
        if (!group.length) return null;
        return (
          <div key={kind}>
            <div className="catrow">{EV_KIND_LABEL[kind]} — {group.length}</div>
            {group.map((it) => <EvidenceRow key={it.id} it={it} onSet={setItem}
              extractor={extractorFor(it.id)} onUpload={ingest} />)}
          </div>
        );
      })}

      {note && <div className="note"><b>Extraction:</b> {note}</div>}

      {res && shown.length === 0 && (
        <div className="note">Every applicable item is recorded as received. Switch to
          “Show all” to review them.</div>
      )}

      <div className="btnrow"><span className="spacer" />
        <button className="btn" onClick={onNext}>Continue to diligence →</button></div>
    </div>
  );
}

function EvidenceRow({ it, onSet, extractor, onUpload }: {
  it: EvidenceItem; onSet: (i: EvidenceItem, p: EvidenceRecord) => void;
  extractor?: ExtractorKind; onUpload?: (i: EvidenceItem, f: File) => void;
}) {
  const [open, setOpen] = useState(false);
  const r = it.record || {};
  const needsUdin = it.udinRequired && it.status === "received" && !r.udin;
  const needsDate = it.status === "received" && !r.dateOfIssue;
  return (
    <div className="secrow">
      <div className="secmain" onClick={() => setOpen((o) => !o)}>
        <span className="statuschip" style={{
          color: EV_STATUS_COLOR[it.status], borderColor: EV_STATUS_COLOR[it.status] + "66",
        }}>{EV_STATUS_LABEL[it.status]}</span>
        <span className="sectitle">{it.title}</span>
        {(needsUdin || needsDate) && <span className="statuschip" style={{
          color: "var(--amber)", borderColor: "var(--amber)66",
        }}>{needsUdin ? "no UDIN" : "undated"}</span>}
        {extractor && <span className="statuschip" style={{
          color: "var(--accent)", borderColor: "var(--accent)66",
        }}>readable</span>}
      </div>
      {open && (
        <div className="secbody">
          <div className="note" style={{ marginTop: 0 }}>
            Signed by <b>{it.partyLabel}</b> · <span className="ddcite">{it.citation}</span>
            {it.backs.length > 0 && <><br />Supports: {it.backs.join(" · ")}</>}
            {it.note && <><br />{it.note}</>}
          </div>
          {extractor && onUpload && (
            <div className="btnrow" style={{ marginTop: 8 }}>
              <label className="btn ghost tiny filelabel">
                ⬆ Upload &amp; read this document
                <input type="file" accept="application/pdf" style={{ display: "none" }}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) onUpload(it, f);
                    e.target.value = "";
                  }} />
              </label>
              <span className="note" style={{ marginTop: 0 }}>
                Fills <code>{extractor.group}</code> and marks this received. Text-layer PDFs only.
              </span>
            </div>
          )}
          <div className="row" style={{ marginTop: 10 }}>
            <div className="field"><label htmlFor={`st-${it.id}`}>Status</label>
              <select id={`st-${it.id}`} value={it.status}
                onChange={(e) => onSet(it, { status: e.target.value as EvidenceStatus })}>
                {(["not_started", "requested", "received", "not_applicable"] as EvidenceStatus[])
                  .map((v) => <option key={v} value={v}>{EV_STATUS_LABEL[v]}</option>)}
              </select></div>
            <div className="field"><label htmlFor={`dt-${it.id}`}>Date of issue</label>
              <input id={`dt-${it.id}`} type="date" value={r.dateOfIssue || ""}
                onChange={(e) => onSet(it, { dateOfIssue: e.target.value || null })} /></div>
            {it.udinRequired && (
              <div className="field"><label htmlFor={`ud-${it.id}`}>UDIN</label>
                <input id={`ud-${it.id}`} value={r.udin || ""} placeholder="verifiable on the ICAI/ICSI portal"
                  onChange={(e) => onSet(it, { udin: e.target.value })} /></div>
            )}
            <div className="field"><label htmlFor={`rf-${it.id}`}>Reference / file</label>
              <input id={`rf-${it.id}`} value={r.reference || ""} placeholder="data-room path or file name"
                onChange={(e) => onSet(it, { reference: e.target.value })} /></div>
          </div>
        </div>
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
  // Ordered for display, then any category the backend adds that this list does not yet know about —
  // a new rule family must never be silently invisible in the dashboard.
  const ORDER = ["ELIGIBILITY", "OFFER_STRUCTURE", "EXCHANGE_REVIEW", "EVIDENCE",
                 "CONSISTENCY", "COMPLETENESS", "ADVISORY"];
  const present = Array.from(new Set((res?.findings || []).map((f) => f.category)));
  const cats = [...ORDER.filter((c) => present.includes(c)),
                ...present.filter((c) => !ORDER.includes(c))];
  const grouped = (c: string) => (res?.findings || []).filter((f) => f.category === c);
  const vColor = res && (res.summary.counts.RED ? "var(--red)" : res.summary.counts.NEEDS_INPUT ? "var(--needs)"
    : res.summary.counts.AMBER ? "var(--amber)" : "var(--green)");
  return (
    <div className="card">
      <h2>5 · Diligence dashboard</h2>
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
              <div className="catrow">{CAT_LABEL[c] ?? c}</div>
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
      <h2>6 · AI narrative — with a zero-hallucinated-numbers guarantee</h2>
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
      <h2>7 · Generate the offer documents</h2>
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

  if (!issuer) return <div className="card"><h2>8 · Reviewer workspace</h2>
    <div className="sub">Load an issuer in step 1 first.</div></div>;
  if (!sess) return <div className="card"><h2>8 · Reviewer workspace</h2>
    <div className="sub">{busy ? "Opening review session…" : "Loading…"}</div></div>;

  const g = sess.gate;
  const groups: string[] = [];
  sess.sections.forEach((s) => { if (!groups.includes(s.group)) groups.push(s.group); });

  return (
    <div className="card">
      <h2>8 · Merchant-banker reviewer workspace</h2>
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

"use client";
import { useEffect, useState } from "react";
import { api, download, fileToBase64, DRAFT_KEY, DOCS_VERSIONS_KEY, ASSETS_ATTACHED_KEY,
  AiStatus, ValidationResult, ExtractionResult, Severity,
  NarrativeResult, NarrativeSection, Segment, ReviewSession, ReviewSectionItem,
  ReviewStatus, ChecklistItem, EvidenceResult, EvidenceItem, EvidenceKind,
  EvidenceRecord, EvidenceStatus, ExtractorKind, ExtractionFragment,
  WorklistResult, WorkTask } from "@/lib/api";
import { persistKV, removeKV, restoreKV } from "@/lib/storage";
import { AppShell } from "@/components/AppShell";
import { humanisePath, UNSOURCED_HINT } from "@/lib/humanise";
import { FirstRun, Term, ReplayExplainers } from "@/components/Explain";
import { Working, STAGES } from "@/components/Loading";
import { GroupedSelect } from "@/components/ui";

const SEV_COLOR: Record<Severity, string> = {
  RED: "var(--red)", NEEDS_INPUT: "var(--needs)", AMBER: "var(--amber)",
  GREEN: "var(--green)", INFO: "var(--info)",
};
// Same plain-language vocabulary the Overview dashboard uses for these severities
// (app/dashboard/page.tsx SEV_LABEL) — the Diligence step is the same underlying
// data and should read like the same product, not a second one with its own jargon.
const SEV_LABEL: Record<Severity, string> = {
  RED: "BLOCKING", NEEDS_INPUT: "NEEDS INPUT", AMBER: "CONFIRM", GREEN: "PASSED", INFO: "NOTE",
};
const TILE_LABEL: Record<Severity, string> = {
  RED: "Blocking findings", NEEDS_INPUT: "Open questions", AMBER: "To confirm",
  GREEN: "Passed", INFO: "Notes",
};
// Actionable severities first, so a first-time reader hits the things that need a
// person before the informational or already-passing ones (dashboard uses the same order).
const SEV_ORDER: Severity[] = ["RED", "NEEDS_INPUT", "AMBER", "INFO", "GREEN"];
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

/* What each step is, for someone who has never done this. Deliberately not a
   tooltip: a first-time user does not know there is anything to hover over. */
const STEP_HELP: { title: string; body: React.ReactNode; next: string }[] = [
  {
    title: "Tell us about your company and the money you want to raise",
    next: "Press “Load demo issuer” to see a filled-in example, or start typing your own details.",
    body: (
      <>
        <p>
          You are making a <Term word="DRHP">Draft Red Herring Prospectus — the document
          you file with the exchange before an IPO. “Red herring” means the price is
          not fixed yet, so it prints as [●] until you set it.</Term>: the document your
          company files before listing on <Term word="NSE Emerge or BSE SME">The two SME
          platforms. A smaller company lists here rather than on the main board, under a
          lighter set of rules — SEBI ICDR Chapter IX.</Term>.
        </p>
        <p>
          Fill in what you know. Anything you leave blank is not a failure — it becomes a
          question addressed to whoever can answer it, and prints as [●] in the document
          until then. We never guess a number for you.
        </p>
      </>
    ),
  },
  {
    title: "Your to-do list, sorted by who has to do it",
    next: "Look at “Your team” first — those are the items nobody else can start for you.",
    body: (
      <>
        <p>
          Everything still missing, turned around to face the person who holds it. Most of it
          already exists as a document somewhere — you are fetching, not writing.
        </p>
        <p>
          The count can go <em>up</em> as you fill things in. That is correct: once we know
          your numbers, the checks can ask questions they could not ask before.
        </p>
      </>
    ),
  },
  {
    title: "Three years of audited figures",
    next: "Upload your audited financial statements, or paste the numbers in and skip the upload.",
    body: (
      <p>
        The <Term word="restated">Your audited accounts, re-presented on one consistent basis
        across all three years so they can be compared. Your statutory auditor produces this
        and signs it.</Term> figures for the last three financial years. Every rupee figure in
        the finished document traces back to one of these, so nothing else can be drafted
        until they are in.
      </p>
    ),
  },
  {
    title: "The paperwork behind each statement",
    next: "Mark anything you already hold as “received” — it is faster than it looks.",
    body: (
      <p>
        A prospectus statement is only as good as the certificate behind it. This tracks 65
        certificates, consents and agreements against the disclosures they support, and shows
        which are needed now versus at the <Term word="RHP">The Red Herring Prospectus —
        the later version, filed once the exchange has given its observations and the price
        band is set. Some consents are only needed then.</Term> stage later.
      </p>
    ),
  },
  {
    title: "What the exchange will pick up on",
    next: "Open questions are answered in the Worklist, not here — use the button near the top of this page to jump there.",
    body: (
      <>
        <p>
          All 57 checks run against what you have entered. Each one names the regulation it
          comes from, so you can disagree with it.
        </p>
        <ul>
          <li><b>Blocking</b> — you cannot file until this is fixed.</li>
          <li><b>Needs input</b> — a question, not a mistake. Somebody has to answer it.</li>
          <li><b>Confirm</b> — correct so far, but verify before filing.</li>
          <li><b>Passed</b> — nothing to do.</li>
        </ul>
      </>
    ),
  },
  {
    title: "The parts a machine can draft",
    next: "Press “Draft with AI”, then click any figure to see which field it came from.",
    body: (
      <>
        <p>
          Risk factors and the business description get a first draft. The model is never
          allowed to write a number: it leaves a marker, and the figure is substituted
          afterwards from your data.
        </p>
        <p>
          Try <b>Adversarial</b> — it deliberately plants a fake figure so you can watch the
          audit catch it.
        </p>
      </>
    ),
  },
  {
    title: "Build the documents",
    next: "Generate both, then read the preview before you send anything to your banker.",
    body: (
      <p>
        A full 36-chapter draft prospectus and the shorter <Term word="abridged prospectus">The
        cut-down version that goes out with the application form. Same facts, a few pages
        instead of hundreds.</Term>, both built from the same record so they cannot contradict
        each other.
      </p>
    ),
  },
  {
    title: "Sign off, section by section",
    next: "Approve each section as you read it. The certificate unlocks when nothing is blocking.",
    body: (
      <p>
        Your <Term word="merchant banker">The SEBI-registered Lead Manager who runs the issue
        and signs the due-diligence certificate. Legally, they file — not you. This tool
        makes their review faster; it does not replace it.</Term> has to certify this document.
        This is where you record who checked what, so their review starts from a finished
        draft rather than a blank one.
      </p>
    ),
  },
];

// A wizard where re-typing everything is the punishment for hitting a validation
// error is a wizard nobody finishes — the studio's whole state round-trips through
// localStorage so a step switch, a stray refresh, or a closed tab never costs the
// promoter their answers. DRAFT_KEY is imported from lib/api.ts so the other pages
// (Dashboard, Findings, Documents, Images, Preview) can read the same saved draft
// instead of always loading the demo issuer.

export default function Page() {
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [step, setStepRaw] = useState(0);
  const [issuer, setIssuerRaw] = useState<any | null>(null);
  const [done, setDoneRaw] = useState<Set<number>>(new Set());
  const [err, setErr] = useState("");
  const [restored, setRestored] = useState(false);

  useEffect(() => { api.aiStatus().then(setAi).catch(() => setAi(null)); }, []);

  // Restore once, on mount — after this, every setter below persists on its own. Falls
  // back to IndexedDB if localStorage came back empty (see lib/storage.ts) — a wipe of
  // one still recovers from the other.
  useEffect(() => {
    (async () => {
      try {
        const saved = JSON.parse((await restoreKV(DRAFT_KEY)) || "null");
        if (saved) {
          if (saved.issuer) setIssuerRaw(saved.issuer);
          if (typeof saved.step === "number") setStepRaw(saved.step);
          if (Array.isArray(saved.done)) setDoneRaw(new Set(saved.done));
        }
      } catch {}
      setRestored(true);
    })();
  }, []);

  const persist = (next: { issuer?: any; step?: number; done?: Set<number> }) => {
    try {
      const prev = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}");
      // Spread ...prev first: DRAFT_KEY also carries the narrative/diligence result
      // caches (written directly by NarrativeStep/DiligenceStep — see DRAFT_KEY's doc
      // comment in lib/api.ts). Writing a bare {issuer, step, done} literal here would
      // silently wipe those on the very next field edit or step switch, which happens
      // constantly — that was the bug that made this fix necessary in the first place.
      persistKV(DRAFT_KEY, JSON.stringify({
        ...prev,
        issuer: "issuer" in next ? next.issuer : (prev.issuer ?? issuer),
        step: "step" in next ? next.step : (prev.step ?? step),
        done: "done" in next ? [...(next.done as Set<number>)] : (prev.done ?? [...done]),
      }));
    } catch {}
  };
  const setIssuer = (v: any) => { setIssuerRaw(v); persist({ issuer: v }); };
  const setStep = (v: number) => { setStepRaw(v); persist({ step: v }); };
  const setDone = (updater: (d: Set<number>) => Set<number>) =>
    setDoneRaw((d) => { const n = updater(d); persist({ done: n }); return n; });

  // Don't render the "start a new company" screen for a fraction of a second before
  // the restore effect above has had a chance to run — it would flash then vanish.
  if (!restored) return null;

  const markDone = (n: number) => setDone((d) => new Set(d).add(n));
  const guard = async (fn: () => Promise<void>) => {
    setErr("");
    try { await fn(); } catch (e: any) { setErr(String(e?.message || e)); }
  };

  return (
    <AppShell
      current="/studio" mainId="studio-main"
      crumb={<>The studio · <b>step {step + 1} of {STEPS.length}</b> · {STEPS[step]}</>}
      badge={ai && (
        <span className={"badge " + (ai.live ? "live" : "mock")}>
          AI: {ai.live ? `${ai.provider} · ${ai.model}` : "offline mock"}
        </span>
      )}
      topbarExtra={
        /* Progress as a bar, not decoration: it answers "how far in am I" at a glance
           while the stepper below answers "which parts are done". */
        <div className="sh-progress" role="progressbar" aria-valuemin={0}
             aria-valuemax={STEPS.length} aria-valuenow={done.size}
             aria-label={`${done.size} of ${STEPS.length} steps complete`}>
          <div className="sh-progressfill" style={{ width: `${(done.size / STEPS.length) * 100}%` }} />
        </div>
      }>
      {/* The visual equivalent of this heading is the breadcrumb plus the active step
          pill; a screen reader gets it as one sentence instead. */}
      <h1 className="sr-only">
        Offer document studio — step {step + 1} of {STEPS.length}: {STEPS[step]}
      </h1>
      <ol className="steps">
        {STEPS.map((s, i) => (
          <li key={s}>
            <button type="button" aria-current={step === i ? "step" : undefined}
                    className={"step" + (step === i ? " active" : "") + (done.has(i) ? " done" : "")}
                    onClick={() => setStep(i)}>
              <span className="n" aria-hidden>{done.has(i) ? "✓" : i + 1}</span>{s}
              {done.has(i) && <span className="sr-only"> (done)</span>}
            </button>
          </li>
        ))}
      </ol>

      {STEP_HELP[step] && (
        <FirstRun id={`studio-step-${step}`} title={STEP_HELP[step].title}
                  next={STEP_HELP[step].next}>
          {STEP_HELP[step].body}
        </FirstRun>
      )}

      {err && <div className="card"><div className="err">⚠ {err}</div></div>}

      {step === 0 && <IssuerStep issuer={issuer} setIssuer={setIssuer} guard={guard}
        onNext={() => { markDone(0); setStep(1); }} />}
      {step === 1 && <WorklistStep issuer={issuer} setIssuer={setIssuer} guard={guard}
        onNext={() => { markDone(1); setStep(2); }} />}
      {step === 2 && <FinancialsStep issuer={issuer} setIssuer={setIssuer} guard={guard} ai={ai}
        onNext={() => { markDone(2); setStep(3); }} />}
      {step === 3 && <DocumentsStep issuer={issuer} setIssuer={setIssuer} guard={guard}
        onNext={() => { markDone(3); setStep(4); }} />}
      {step === 4 && <DiligenceStep issuer={issuer} guard={guard}
        onNext={() => { markDone(4); setStep(5); }}
        onGoToWorklist={() => setStep(1)} />}
      {step === 5 && <NarrativeStep issuer={issuer} guard={guard} ai={ai}
        onNext={() => { markDone(5); setStep(6); }} />}
      {step === 6 && <GenerateStep issuer={issuer} guard={guard} onDone={() => markDone(6)} />}
      {step === 7 && <ReviewStep issuer={issuer} guard={guard} onCertified={() => markDone(7)} />}

      <p className="studio-foot">
        <ReplayExplainers ids={STEPS.map((_, i) => `studio-step-${i}`)} />
      </p>
    </AppShell>
  );
}

/** Merge one field into the DRAFT_KEY JSON blob without touching the rest of it. Used by
 *  NarrativeStep and DiligenceStep to cache an expensive result under the same draft the
 *  studio already persists — they only get `issuer`/`guard` as props, not Page's own
 *  `persist()` closure, so they read-merge-write localStorage directly instead. */
function persistCacheField(key: "narrative" | "diligence", value: any) {
  try {
    const prev = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}");
    persistKV(DRAFT_KEY, JSON.stringify({ ...prev, [key]: value }));
  } catch {}
}

/** A wholesale new issuer invalidates every cache keyed to the PREVIOUS issuer — showing a
 *  cached AI draft or validation result for a different company would be actively wrong to
 *  show, not just stale. Called only from IssuerStep's load()/startBlank() below (loading an
 *  entirely new issuer object), never from the many other setIssuer(...) calls elsewhere in
 *  the studio (e.g. TaskEditor's write() for a single field edit) — those are incremental
 *  edits to the SAME issuer and must not throw away an 86-second draft over one field.
 *
 *  narrative/diligence live inside DRAFT_KEY, the same object the studio already persists.
 *  documents/page.tsx's upload history and assets/page.tsx's attached-file list live on
 *  their own routes under their own namespaced keys (DOCS_VERSIONS_KEY, ASSETS_ATTACHED_KEY)
 *  — there is no shared React state to reset from here, so they are cleared directly via
 *  localStorage instead. */
function clearDownstreamCaches() {
  try {
    const prev = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}");
    delete prev.narrative;
    delete prev.diligence;
    persistKV(DRAFT_KEY, JSON.stringify(prev));
  } catch {}
  removeKV(DOCS_VERSIONS_KEY);
  removeKV(ASSETS_ATTACHED_KEY);
}

function IssuerStep({ issuer, setIssuer, guard, onNext }: any) {
  const [loading, setLoading] = useState<null | "demo" | "blank">(null);
  const load = () => guard(async () => {
    setLoading("demo");
    try { setIssuer(await api.demo()); clearDownstreamCaches(); } finally { setLoading(null); }
  });
  // Starting from the demo means every disclosure you do not edit is inherited from a company
  // that does not exist. This is the path that starts from yours.
  const startBlank = () => guard(async () => {
    setLoading("blank");
    try { setIssuer(await api.blank()); clearDownstreamCaches(); } finally { setLoading(null); }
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
              {loading === "demo" ? "Loading…" : "Load demo issuer (Norspin International)"}</button>
          </div>
          <div className="note">
            Starting new gives you an empty issuer: nothing is asserted about your company, every
            disclosure renders as <code>[●]</code>, and the diligence dashboard lists exactly what is
            still needed. The demo is a real BSE SME issuer for exploring the output — anything you do
            not edit stays Norspin&apos;s.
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
  ["debarredBySebi", "Is the company, any promoter or any director debarred by SEBI?"],
  ["wilfulDefaulter", "Has any of them been declared a wilful defaulter / fraudulent borrower?"],
  ["fugitiveEconomicOffender", "Is any of them a fugitive economic offender?"],
  ["promoterGroupWilfulDefaulter", "Any promoter group member a wilful defaulter / fraudulent borrower?"],
  ["promoterGroupFugitiveEO", "Any promoter group member a fugitive economic offender?"],
  ["promoterGroupDebarredBySebi", "Any promoter group member debarred by SEBI?"],
  ["promoterDirectorOfDebarredCompany", "Any promoter/director also of a debarred company?"],
  ["promoterChangeLastYear", "Have the promoters changed in the last year?"],
  ["insolvencyProceedings", "Are insolvency proceedings pending against the company?"],
  ["bifrReferred", "Has the company been referred to the BIFR / subject to NCLT proceedings?"],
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
function WorklistStep({ issuer, setIssuer, guard, onNext }: any) {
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
        ask specific questions they could not ask before. This is the same open questions shown
        in Diligence and Findings, reorganised by who has to answer each one — work from here.</div>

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
            <TaskRow key={t.id} t={t} issuer={issuer} setIssuer={setIssuer} onSaved={load} />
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

/* ── Inline task editors ──────────────────────────────────────────────────────
   A worklist that only lists work is half a tool. Each "Enter" or "Write" task
   opens the actual inputs for the fields behind it, so the promoter answers where
   they are told about it rather than hunting for a form. Fields with no editor yet
   say plainly where they are handled instead of pretending to be fillable.        */

type FieldSpec =
  | { type: "text" | "textarea" | "date" | "number"; label: string; placeholder?: string }
  | { type: "address"; label: string }
  | { type: "strlist"; label: string; item: string; wrap?: "text" }
  | { type: "tri"; label: string }
  | { type: "rows"; label: string; item: string; cols: { key: string; label: string; type?: string; default?: string }[];
      // Some rows fields are meaningfully empty (a promoter genuinely has no pledged shares) —
      // for those, offer an explicit "confirm zero" action rather than making the promoter
      // add-then-delete a row just to write []. Fields where empty isn't a real answer (every
      // issuer has shareholders) omit this and keep the plain "+ Add a …" affordance only.
      confirmEmptyLabel?: string }
  | { type: "elsewhere"; label: string; where: string };

const ADDRESS_PARTS = [
  ["line1", "Address line 1"], ["line2", "Address line 2 (optional)"],
  ["city", "City"], ["state", "State"], ["pincode", "PIN code"],
];

const FIELD_SPEC: Record<string, FieldSpec> = {
  "identity.cin": { type: "text", label: "Corporate Identity Number (CIN)", placeholder: "U40101MP2007PLC019448" },
  "identity.incorporationDate": { type: "date", label: "Date of incorporation" },
  "identity.rocOffice": { type: "text", label: "Registrar of Companies", placeholder: "RoC, Gwalior" },
  "identity.website": { type: "text", label: "Company website", placeholder: "https://www.laxyo.com" },
  "identity.registeredOffice": { type: "address", label: "Registered office" },
  "identity.complianceOfficer.name": { type: "text", label: "Company Secretary & Compliance Officer" },
  "business.overview": { type: "textarea", label: "What your company does, in plain language" },
  "business.strengths": { type: "strlist", label: "Your competitive strengths", item: "strength", wrap: "text" },
  "business.strategies": { type: "strlist", label: "Your strategies", item: "strategy" },
  "business.verticals": {
    type: "rows", label: "Business Verticals / Segments", item: "vertical",
    cols: [{ key: "name", label: "Vertical Name" }, { key: "description", label: "Description" }],
  },
  "industry.summaryParagraphs": { type: "strlist", label: "Industry report extracts", item: "paragraph" },
  "industry.reportSource": { type: "text", label: "Industry report title / short name", placeholder: "KEN Research Report" },
  "industry.reportProvider": { type: "text", label: "Industry research agency name", placeholder: "Ken Research Private Limited" },
  "capitalStructure.sharesOutstanding": { type: "number", label: "Total equity shares outstanding" },
  "capitalStructure.periodWaca.last1Yr.waca": { type: "number", label: "WACA of shares acquired in last 1 year (₹/share)" },
  "capitalStructure.periodWaca.last18Mo.waca": { type: "number", label: "WACA of shares acquired in last 18 months (₹/share)" },
  "capitalStructure.periodWaca.last3Yr.waca": { type: "number", label: "WACA of shares acquired in last 3 years (₹/share)" },
  "offer.documentDates.draftDate": { type: "date", label: "Intended date of the draft filing" },
  "offer.documentDates.boardApprovalDate": { type: "date", label: "Board resolution date for IPO" },
  "offer.documentDates.shareholderApprovalDate": { type: "date", label: "Shareholder resolution date for IPO" },
  "offer.qrCodeUrl": { type: "text", label: "URL the QR code should point to", placeholder: "https://" },
  "offer.reservations.marketMakerPortionShares": { type: "number", label: "Market maker reservation portion (shares)" },
  "capitalStructure.holders": {
    type: "rows", label: "Shareholders (Cap Table)", item: "shareholder",
    cols: [
      { key: "name", label: "Name" },
      { key: "category", label: "Category (promoter / promoter_group / public)", default: "promoter" },
      { key: "shares", label: "Shares held", type: "number" },
      { key: "waca", label: "WACA (₹/share)", type: "number" },
      { key: "sharesAcquiredLast1Yr", label: "Shares acquired last 1 yr", type: "number" },
    ],
  },
  "capitalStructure.pledgedShares": {
    type: "rows", label: "Shares Pledged by Promoters / Promoter Group", item: "pledge",
    confirmEmptyLabel: "Confirm — none of our Promoters' shares are pledged",
    cols: [
      { key: "holderName", label: "Name (must match the cap table)" },
      { key: "sharesPledged", label: "Shares pledged", type: "number" },
      { key: "pledgee", label: "Pledgee (lender / entity)" },
      { key: "dateOfPledge", label: "Date of pledge", type: "date" },
      { key: "status", label: "Status (subsisting / released)", default: "subsisting" },
    ],
  },
  "people.directors": {
    type: "rows", label: "Directors", item: "director",
    cols: [
      { key: "name", label: "Name" }, { key: "designation", label: "Designation" },
      { key: "din", label: "DIN" }, { key: "age", label: "Age", type: "number" },
    ],
  },
  "legal.governmentApprovals": {
    type: "rows", label: "Licences and approvals", item: "approval",
    cols: [
      { key: "approval", label: "Approval / licence" },
      { key: "authority", label: "Issuing authority" },
      { key: "registrationNumber", label: "Registration no." },
      { key: "status", label: "Status (obtained / applied / not_yet_applied)", default: "not_yet_applied" },
    ],
  },
  "people.promoters": {
    type: "rows", label: "Promoter Profiles (DAP §3 & Prospectus)", item: "promoter",
    cols: [
      { key: "name", label: "Name" },
      { key: "kind", label: "Type (individual / body_corporate / llp)", default: "individual" },
      { key: "pronoun", label: "Pronoun (He / She)", default: "He" },
      { key: "experienceYears", label: "Experience (years)", type: "number" },
      { key: "experienceDomain", label: "Domain / sector" },
      { key: "associatedSince", label: "Associated since" },
      { key: "responsibilities", label: "Responsibilities" },
    ],
  },
  "riskFactors.top10": {
    type: "rows", label: "Top 10 Risk Factors (for DAP §8 & summary)", item: "risk factor",
    cols: [
      { key: "text", label: "Risk factor title / summary" },
      { key: "archetype", label: "Archetype (concentration / raw_material / working_capital / litigation / capex)", default: "concentration" },
    ],
  },
  "riskFactors": {
    type: "rows", label: "Top 10 Risk Factors", item: "risk factor",
    cols: [
      { key: "text", label: "Risk factor title / summary" },
      { key: "archetype", label: "Archetype (concentration / raw_material / working_capital / litigation / capex)", default: "concentration" },
    ],
  },
  "objects.items": {
    type: "rows", label: "Objects of the Issue", item: "object item",
    cols: [
      { key: "particulars", label: "Particulars" },
      { key: "kind", label: "Kind (capex / working_capital / debt_repayment / general_corporate / issue_expenses)", default: "capex" },
      { key: "amountMn", label: "Amount (₹ mn)", type: "number" },
      { key: "briefDescription", label: "Brief Description" },
    ],
  },
  "objects.monitoringAgencyRequired": {
    type: "tri", label: "Monitoring Agency appointed (mandatory under Reg 262 if fresh issue > ₹ 50 crore)?",
  },
  "financials.kpis": {
    type: "rows", label: "Key Performance Indicators (KPIs)", item: "KPI",
    cols: [
      { key: "name", label: "KPI Name" },
      { key: "kind", label: "Kind (operational / financial-gaap / financial-nongaap)", default: "operational" },
      { key: "unit", label: "Unit (e.g. ₹ in million / % / number / times)", default: "₹ in million" },
      { key: "definition", label: "Definition / Formula" },
    ],
  },
  "financials.kpiCertification.auditCommitteeResolutionDate": {
    type: "date", label: "Audit Committee Resolution Date for KPIs",
  },
  "financials.kpiCertification.certDate": {
    type: "date", label: "CA KPI Certificate Date",
  },
  "legal.litigation": {
    type: "rows", label: "Litigation Summary", item: "litigation category",
    cols: [
      { key: "entityClass", label: "Entity (company / directors / promoters / group_companies)", default: "company" },
      { key: "direction", label: "Direction (by / against)", default: "against" },
      { key: "category", label: "Category (criminal / tax / statutory_regulatory / sebi_exchange_disciplinary_5yr / material_civil)", default: "tax" },
      { key: "count", label: "Count (number or Nil)", type: "number" },
      { key: "amountMn", label: "Amount ₹ mn (number, Nil, or Not Quantifiable)", type: "number" },
    ],
  },
  "intermediaries.leadManagers": {
    type: "rows", label: "Lead Managers (BRLMs)", item: "lead manager",
    cols: [
      { key: "name", label: "Lead Manager Name" },
      { key: "sebiRegistrationNo", label: "SEBI Reg. No." },
      { key: "contactPerson", label: "Contact Person" },
      { key: "email", label: "Email" },
      { key: "telephone", label: "Telephone" },
      { key: "website", label: "Website" },
    ],
  },
  "intermediaries.registrar": {
    type: "text", label: "Registrar Name", placeholder: "Bigshare Services Private Limited",
  },
  "intermediaries.registrar.name": { type: "text", label: "Registrar Name", placeholder: "Bigshare Services Private Limited" },
  "intermediaries.registrar.sebiRegistrationNo": { type: "text", label: "Registrar SEBI Reg. No.", placeholder: "INR000001385" },
  "intermediaries.registrar.contactPerson": { type: "text", label: "Registrar Contact Person" },
  "intermediaries.registrar.email": { type: "text", label: "Registrar Email" },
  "intermediaries.marketMaker.name": { type: "text", label: "Market Maker Name" },
  "intermediaries.marketMaker.sebiRegistrationNo": { type: "text", label: "Market Maker SEBI Reg. No." },
  "intermediaries.statutoryAuditor.firmName": { type: "text", label: "Statutory Auditor Firm Name" },
  "intermediaries.statutoryAuditor.frn": { type: "text", label: "Statutory Auditor FRN" },
  "intermediaries.statutoryAuditor.peerReviewCertNo": { type: "text", label: "Peer Review Certificate No." },
  "intermediaries.certifyingCA.firmName": { type: "text", label: "Certifying CA Firm Name" },
  "intermediaries.certifyingCA.frn": { type: "text", label: "Certifying CA FRN" },
  "intermediaries.certifyingCA.certificates": {
    type: "rows", label: "CA Certificates", item: "certificate",
    cols: [
      { key: "purpose", label: "Purpose (KPI / WACA / other)", default: "KPI" },
      { key: "date", label: "Certificate Date", type: "date" },
    ],
  },
  "financials.periods": { type: "elsewhere", label: "Financial figures", where: "the Financials step, or by uploading your audited accounts in Documents" },
  "financials.relatedParty": { type: "elsewhere", label: "Related-party transactions", where: "the related-party schedule in your audited accounts" },
};

function specFor(path: string): FieldSpec | null {
  if (FIELD_SPEC[path]) return FIELD_SPEC[path];
  if (path.startsWith("legal.regulatoryDeclarations."))
    return { type: "tri", label: declLabel(path.split(".").pop() || "") };
  if (path.startsWith("capitalStructure.periodWaca."))
    return { type: "number", label: `Period WACA ${path.split(".").pop()} (₹/share)` };
  if (path.startsWith("intermediaries.statutoryAuditor."))
    return { type: "text", label: `Statutory Auditor ${path.split(".").pop()}` };
  if (path.startsWith("intermediaries.registrar."))
    return { type: "text", label: `Registrar ${path.split(".").pop()}` };
  if (path.startsWith("intermediaries.certifyingCA."))
    return { type: "text", label: `Certifying CA ${path.split(".").pop()}` };
  if (path.startsWith("intermediaries."))
    return { type: "elsewhere", label: path.split(".").pop() || path, where: "your appointment letters" };
  return null;
}

function declLabel(key: string): string {
  const m: Record<string, string> = {
    debarredBySebi: "Is the company, any promoter or any director debarred by SEBI?",
    wilfulDefaulter: "Has any of them been declared a wilful defaulter / fraudulent borrower?",
    fugitiveEconomicOffender: "Is any of them a fugitive economic offender?",
    promoterGroupWilfulDefaulter: "Is any promoter GROUP member a wilful defaulter?",
    promoterGroupFugitiveEO: "Is any promoter group member a fugitive economic offender?",
    promoterGroupDebarredBySebi: "Is any promoter group member debarred by SEBI?",
    promoterDirectorOfDebarredCompany: "Is any promoter or director also of a debarred company?",
    promoterChangeLastYear: "Have the promoters changed in the last year?",
    insolvencyProceedings: "Are insolvency proceedings pending against the company?",
    bifrReferred: "Has the company been referred to the BIFR / subject to NCLT proceedings?",
  };
  return m[key] || key;
}

function getPath(obj: any, path: string) {
  return path.split(".").reduce((o, k) => (o == null ? o : o[k]), obj);
}

function TaskEditor({ issuer, setIssuer, task, onSaved }: {
  issuer: any; setIssuer: (v: any) => void; task: WorkTask; onSaved: () => void;
}) {
  let fields = task.fields || [];
  if (fields.includes("legal.regulatoryDeclarations")) {
    const decls = [
      "debarredBySebi", "wilfulDefaulter", "fugitiveEconomicOffender",
      "promoterGroupWilfulDefaulter", "promoterGroupFugitiveEO",
      "promoterGroupDebarredBySebi", "promoterDirectorOfDebarredCompany",
      "promoterChangeLastYear", "insolvencyProceedings", "bifrReferred"
    ].map((k) => `legal.regulatoryDeclarations.${k}`);
    fields = fields.filter((f) => f !== "legal.regulatoryDeclarations").concat(decls);
  }
  if (fields.includes("capitalStructure.periodWaca")) {
    fields = fields.filter((f) => f !== "capitalStructure.periodWaca").concat([
      "capitalStructure.periodWaca.last1Yr.waca",
      "capitalStructure.periodWaca.last18Mo.waca",
      "capitalStructure.periodWaca.last3Yr.waca"
    ]);
  }
  if (fields.includes("financials.kpiCertification")) {
    fields = fields.filter((f) => f !== "financials.kpiCertification").concat([
      "financials.kpiCertification.auditCommitteeResolutionDate",
      "financials.kpiCertification.certDate"
    ]);
  }
  if (fields.includes("intermediaries.statutoryAuditor")) {
    fields = fields.filter((f) => f !== "intermediaries.statutoryAuditor").concat([
      "intermediaries.statutoryAuditor.firmName",
      "intermediaries.statutoryAuditor.frn",
      "intermediaries.statutoryAuditor.peerReviewCertNo"
    ]);
  }
  if (fields.includes("intermediaries.registrar")) {
    fields = fields.filter((f) => f !== "intermediaries.registrar").concat([
      "intermediaries.registrar.name",
      "intermediaries.registrar.sebiRegistrationNo",
      "intermediaries.registrar.contactPerson",
      "intermediaries.registrar.email"
    ]);
  }

  const editable = fields.filter((f) => specFor(f) && specFor(f)!.type !== "elsewhere");
  const elsewhere = fields.filter((f) => specFor(f)?.type === "elsewhere");
  const unknown = fields.filter((f) => !specFor(f));

  const write = (path: string, val: any) => {
    const next = structuredClone(issuer);
    const parts = path.split(".");
    let o = next;
    for (let i = 0; i < parts.length - 1; i++) {
      if (o[parts[i]] === null || typeof o[parts[i]] !== "object") o[parts[i]] = {};
      o = o[parts[i]];
    }
    o[parts[parts.length - 1]] = val;
    next.meta = next.meta || {}; next.meta.fieldProvenance = next.meta.fieldProvenance || {};
    next.meta.fieldProvenance[path] = { source: "wizard", approvedAt: new Date().toISOString() };
    setIssuer(next);
  };

  return (
    <div className="secbody">
      {editable.map((path) => {
        const sp = specFor(path)!;
        const cur = getPath(issuer, path);
        if (sp.type === "address") {
          const a = cur || {};
          return (
            <div key={path}>
              <div className="catrow">{sp.label}</div>
              <div className="row">
                {ADDRESS_PARTS.map(([k, lbl]) => (
                  <div className="field" key={k}>
                    <label htmlFor={`${path}.${k}`}>{lbl}</label>
                    <input id={`${path}.${k}`} value={a[k] ?? ""}
                      onChange={(e) => write(`${path}.${k}`, e.target.value)} />
                  </div>
                ))}
              </div>
            </div>
          );
        }
        if (sp.type === "tri") {
          return <div className="row" key={path}>
            <Tri id={`w-${path}`} label={sp.label} value={cur}
              onChange={(v) => write(path, v)} /></div>;
        }
        if (sp.type === "strlist") {
          const list: any[] = Array.isArray(cur) ? cur : [];
          // Some fields (e.g. business.strengths) store {text, sourcedClaim?} objects per
          // the schema, not bare strings — wrap/unwrap here so this one editor still works
          // for both, and never writes a shape the schema will reject.
          const get = (v: any) => (sp.wrap === "text" ? (typeof v === "string" ? v : v?.text ?? "") : v);
          const put = (v: string) => (sp.wrap === "text" ? { text: v } : v);
          return (
            <div key={path}>
              <div className="catrow">{sp.label}</div>
              {list.map((v, i) => (
                <div className="btnrow" key={i} style={{ marginTop: 4 }}>
                  <input className="cmtin" value={get(v)} onChange={(e) => {
                    const n = [...list]; n[i] = put(e.target.value); write(path, n);
                  }} />
                  <button className="btn ghost tiny"
                    onClick={() => write(path, list.filter((_, j) => j !== i))}>✕</button>
                </div>
              ))}
              <div className="btnrow">
                <button className="btn ghost tiny" onClick={() => write(path, [...list, put("")])}>
                  + Add a {sp.item}</button>
              </div>
            </div>
          );
        }
        if (sp.type === "rows") {
          const rows: any[] = Array.isArray(cur) ? cur : [];
          return (
            <div key={path}>
              <div className="catrow">{sp.label}</div>
              {rows.length > 0 && (
                <div className="scrollbox">
                  <table className="data">
                    <thead><tr>{sp.cols.map((c) => <th key={c.key}>{c.label}</th>)}<th /></tr></thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={i}>
                          {sp.cols.map((c) => (
                            <td key={c.key}>
                              <input className="cell" type={c.type === "number" ? "number" : "text"}
                                value={r[c.key] ?? ""} onChange={(e) => {
                                  const n = structuredClone(rows);
                                  n[i][c.key] = c.type === "number"
                                    ? (e.target.value === "" ? null : Number(e.target.value))
                                    : e.target.value;
                                  write(path, n);
                                }} />
                            </td>
                          ))}
                          <td><button className="btn ghost tiny"
                            onClick={() => write(path, rows.filter((_, j) => j !== i))}>✕</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="btnrow">
                <button className="btn ghost tiny"
                  onClick={() => write(path, [...rows, Object.fromEntries(
                    // a numeric column must start as null, not "" — the schema types it as a number
                    sp.cols.map((c) => [c.key, c.type === "number" ? null : (c.default ?? "")]))])}>
                  + Add a {sp.item}</button>
                {sp.confirmEmptyLabel && rows.length === 0 && (
                  <button className="btn ghost tiny" onClick={() => write(path, [])}>
                    {sp.confirmEmptyLabel}</button>
                )}
              </div>
            </div>
          );
        }
        // text / textarea / date / number
        return (
          <div className="field" key={path} style={{ maxWidth: sp.type === "textarea" ? "100%" : 420 }}>
            <label htmlFor={`w-${path}`}>{sp.label}</label>
            {sp.type === "textarea"
              ? <textarea id={`w-${path}`} value={cur ?? ""} onChange={(e) => write(path, e.target.value)} />
              : <input id={`w-${path}`} type={sp.type === "date" ? "date" : sp.type === "number" ? "number" : "text"}
                  placeholder={(sp as any).placeholder} value={cur ?? ""}
                  onChange={(e) => write(path,
                    sp.type === "number" ? (e.target.value === "" ? null : Number(e.target.value))
                                         : e.target.value)} />}
          </div>
        );
      })}

      {elsewhere.map((path) => {
        const sp = specFor(path) as { label: string; where: string };
        return <div className="note" key={path} style={{ marginTop: 6 }}>
          <b>{sp.label}</b> comes from {sp.where}.</div>;
      })}
      {unknown.length > 0 && (
        <div className="note" style={{ marginTop: 6 }}>
          No inline editor yet for: <code>{unknown.join(", ")}</code>. Provide these by uploading the
          source document, or edit the issuer JSON directly.
        </div>
      )}

      {editable.length > 0 && (
        <div className="btnrow">
          <button className="btn tiny" onClick={onSaved}>Done — re-check my worklist</button>
        </div>
      )}
    </div>
  );
}

function TaskRow({ t, issuer, setIssuer, onSaved }: {
  t: WorkTask; issuer: any; setIssuer: (v: any) => void; onSaved: () => void;
}) {
  const [open, setOpen] = useState(false);
  const answerable = t.kind !== "collect" && (t.fields || []).some((f) => specFor(f));
  return (
    <div className="secrow">
      <div className="secmain" onClick={() => answerable && setOpen((o) => !o)}
           style={{ cursor: answerable ? "pointer" : "default" }}>
        <span className="statuschip" style={{
          color: t.kind === "write" ? "var(--needs)" : t.kind === "provide"
            ? "var(--amber)" : "var(--info)",
          borderColor: "var(--line)",
        }} title={TASK_KIND[t.kind]?.hint}>{TASK_KIND[t.kind]?.label}</span>
        <span className="sectitle">{t.title}</span>
        {answerable && <span className="statuschip" style={{
          color: "var(--accent)", borderColor: "var(--accent)66",
        }}>{open ? "close" : "answer here"}</span>}
      </div>
      {!open && (
        <div className="secbody" style={{ paddingTop: 0 }}>
          <div className="note" style={{ marginTop: 0 }}>
            {t.how}
            {t.supports && t.supports.length > 0 && <> · Needed for: {t.supports.join(" · ")}</>}
          </div>
        </div>
      )}
      {open && <TaskEditor issuer={issuer} setIssuer={setIssuer} task={t}
                           onSaved={() => { setOpen(false); onSaved(); }} />}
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
    if (res!.gaap) next.financials.gaap = res!.gaap;
    // Merge extracted numbers onto existing periods by order (demo keeps richer fields intact).
    // The extractor may return null for fields it found no figure for, and an existing period
    // (demo data, or a field never filled in) may already carry one — either way, drop nulls from
    // the merged result: the schema types these fields as number-only, not nullable.
    const existing: any[] = next.financials.periods || [];
    next.financials.periods = res!.periods.map((p, i) => {
      const merged = { ...existing[i], ...p };
      return Object.fromEntries(Object.entries(merged).filter(([, v]) => v !== null && v !== undefined));
    });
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
            {res.provenance.extractedBy.degradedFrom
              ? <span className="bad">⚠ {res.provenance.extractedBy.degradedFrom} failed on this call
                  ({res.provenance.extractedBy.degradedReason ?? "no reason given"}) — these are mock
                  figures, not read from your upload.</span>
              : <>Extracted by <b>{res.provenance.extractedBy.provider}</b>
                  {res.provenance.extractedBy.live ? ` (${res.provenance.extractedBy.model})` : " (mock)"}.</>}
            {" "}Tie-checks: {res.checks.length === 0 ? "none run" :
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
// Extractor group -> what a promoter reads on this page, not the internal key.
const DOC_GROUP_LABEL: Record<string, string> = {
  financials: "Financials", identity: "Company identity", capitalStructure: "Capital structure",
  people: "People", objects: "Objects of the issue", legal: "Legal & regulatory",
};

/* Shared by the per-evidence-item uploader (ingest, below) and the generic "read this
   as" uploader (GenericUpload): reads a fragment onto issuer[group], recording where
   each merged key came from. Pulled out because two upload paths need to apply the
   same fragment the same way, and drifting the merge logic between them would let one
   silently miss a field the other keeps. */
function mergeExtractionFragment(issuer: any, group: string, frag: ExtractionFragment,
                                 documentRef: string): { next: any; merged: string[] } {
  const next = structuredClone(issuer);
  next[group] = next[group] || {};
  next.meta = next.meta || {}; next.meta.fieldProvenance = next.meta.fieldProvenance || {};
  const skip = new Set(["kind", "group", "provenance", "checks"]);
  const merged: string[] = [];
  for (const [key, val] of Object.entries(frag)) {
    if (skip.has(key) || val === null || val === undefined) continue;
    next[group][key] = val;
    next.meta.fieldProvenance[`${group}.${key}`] = {
      source: "upload", documentRef, approvedAt: new Date().toISOString(),
    };
    merged.push(key);
  }
  return { next, merged };
}

function extractionNote(fileName: string, group: string, merged: string[], frag: ExtractionFragment): string {
  const bad = (frag.checks || []).filter((c) => !c.ok);
  const eb = frag.provenance.extractedBy;
  const providerNote = eb.degradedFrom
    ? ` ⚠ ${eb.degradedFrom} failed on this call (${eb.degradedReason ?? "no reason given"}) — these`
      + " are mock values, not read from your file."
    : ` Extracted by ${eb.provider}` + (eb.live ? "." : " (mock — no API key set).");
  return `Read ${fileName} → ${group}: ${merged.join(", ") || "nothing extracted"}. `
    + (bad.length ? `${bad.length} check(s) need attention: ${bad.map((c) => c.check).join("; ")}.`
                  : `${(frag.checks || []).length} check(s) passed.`)
    + providerNote;
}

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

  // evidence id -> the extractor that reads that document. Two kinds (currently
  // "people" and "objects") share one evidenceId ("doc.board-resolution" — both are
  // plausibly the same board resolution), so this can only ever surface ONE of them
  // per evidence row; whichever kind is not picked stays reachable only through the
  // generic uploader below, which selects by kind, not by evidence row.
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
      const { next, merged } = mergeExtractionFragment(issuer, k.group, frag, item.id);
      const bucket = item.kind + "s";
      next.evidence = next.evidence || {}; next.evidence[bucket] = next.evidence[bucket] || [];
      const arr = next.evidence[bucket];
      const i = arr.findIndex((r: any) => r?.id === item.id);
      const rec = { id: item.id, status: "received", reference: file.name };
      if (i === -1) arr.push(rec); else arr[i] = { ...arr[i], ...rec };
      setIssuer(next);
      setRes(await api.evidence(next));
      setNote(extractionNote(file.name, k.group, merged, frag));
    } finally { setBusy(false); }
  });

  /* Any of the 6 extractable kinds, chosen explicitly rather than found via an evidence
     row — the path for "objects" and "legal", which have no evidence item they win
     (see extractorFor's note above). Does not touch evidence status: there is no single
     catalogue item that unambiguously corresponds to what was uploaded, and guessing
     one would mark something "received" that nobody actually confirmed. */
  const ingestAs = (kind: string, file: File) => guard(async () => {
    const k = kinds.find((x) => x.kind === kind);
    if (!k) return;
    setBusy(true); setNote("");
    try {
      const frag: ExtractionFragment = await api.extract(k.kind, { pdfBase64: await fileToBase64(file) });
      const { next, merged } = mergeExtractionFragment(issuer, k.group, frag, `upload:${kind}`);
      setIssuer(next);
      setNote(extractionNote(file.name, k.group, merged, frag));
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

      {kinds.length > 0 && <GenericUpload kinds={kinds} busy={busy} onUpload={ingestAs} />}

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

/* A second way in, beside the per-evidence-item uploads above: pick what a document IS,
   rather than hoping it lines up with one particular evidence row. Exists because two
   extractor kinds ("people", "objects") currently share one evidence row's id — only one
   of them can ever be the row's "readable" upload target — so without this, the other has
   no upload path in the studio at all. Kept available for every kind, not just the
   colliding ones, since picking explicitly is never wrong, only sometimes redundant. */
function GenericUpload({ kinds, busy, onUpload }: {
  kinds: ExtractorKind[]; busy: boolean; onUpload: (kind: string, file: File) => void;
}) {
  const [kind, setKind] = useState(kinds[0]?.kind ?? "");
  const groups = Object.entries(
    kinds.reduce<Record<string, ExtractorKind[]>>((acc, k) => {
      (acc[k.group] ??= []).push(k); return acc;
    }, {})
  ).map(([group, list]) => ({
    label: DOC_GROUP_LABEL[group] ?? group,
    options: list.map((k) => ({ value: k.kind, label: k.label })),
  }));
  return (
    <div className="subcard">
      <div className="catrow">Or: upload any source document and tell us what it is</div>
      <div className="note" style={{ marginTop: 0 }}>
        For a document that does not match one specific evidence item below — a board
        resolution covering objects of the issue, say — pick what it is and drop it here.
      </div>
      <div className="btnrow">
        <GroupedSelect id="doc-generic-kind" ariaLabel="Read this as" value={kind}
          onChange={setKind} groups={groups} />
        <label className="btn ghost tiny filelabel">
          {busy ? "Reading…" : "⬆ Upload"}
          <input type="file" accept="application/pdf" style={{ display: "none" }} disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f && kind) onUpload(kind, f);
              e.target.value = "";
            }} />
        </label>
      </div>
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

function DiligenceStep({ issuer, guard, onNext, onGoToWorklist }: any) {
  const [res, setRes] = useState<ValidationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const run = () => guard(async () => {
    setBusy(true);
    try {
      const r = await api.validate(issuer);
      setRes(r);
      persistCacheField("diligence", r);
    } finally { setBusy(false); }
  });
  // DiligenceStep unmounts on every studio step switch (studio/page.tsx renders steps as
  // `{step === N && <Step .../>}`), so without restoring a cached run here, glancing at
  // another step and coming back re-runs the checks for no reason. Restore (falling back
  // to IndexedDB if localStorage came back empty — see lib/storage.ts) in the same effect
  // that decides whether to run, kept as one effect so a naive two-effect version can't
  // race and overwrite a just-restored cache with a fresh empty fetch; only fall back to
  // a fresh run when nothing was cached at all (first visit, or after IssuerStep's
  // clearDownstreamCaches wiped it for a new issuer).
  useEffect(() => {
    (async () => {
      let cached: ValidationResult | null = null;
      try {
        const saved = JSON.parse((await restoreKV(DRAFT_KEY)) || "null");
        if (saved?.diligence) cached = saved.diligence;
      } catch {}
      if (cached) setRes(cached);
      else if (issuer) run();
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // Ordered for display, then any category the backend adds that this list does not yet know about —
  // a new rule family must never be silently invisible in the dashboard.
  const ORDER = ["ELIGIBILITY", "OFFER_STRUCTURE", "EXCHANGE_REVIEW", "EVIDENCE",
                 "CONSISTENCY", "COMPLETENESS", "ADVISORY"];
  const present = Array.from(new Set((res?.findings || []).map((f) => f.category)));
  const cats = [...ORDER.filter((c) => present.includes(c)),
                ...present.filter((c) => !ORDER.includes(c))];
  const grouped = (c: string) => (res?.findings || []).filter((f) => f.category === c);
  // Within a category, actionable findings surface first (see SEV_ORDER above) instead
  // of whatever order the backend happened to return them in.
  const groupedSorted = (c: string) =>
    grouped(c).filter((f) => f.severity !== "GREEN")
      .sort((a, b) => SEV_ORDER.indexOf(a.severity) - SEV_ORDER.indexOf(b.severity));
  const vColor = res && (res.summary.counts.RED ? "var(--red)" : res.summary.counts.NEEDS_INPUT ? "var(--needs)"
    : res.summary.counts.AMBER ? "var(--amber)" : "var(--green)");
  const openQuestions = res?.summary.counts.NEEDS_INPUT ?? 0;
  return (
    <div className="card">
      <h2>5 · Diligence dashboard</h2>
      <div className="sub">Every check cites its regulation. <b>Blocking</b> means you cannot file until it is
        fixed. <b>Needs input</b> is a question, not a mistake — somebody has to answer it. <b>Confirm</b> is
        correct so far but unverified. <b>Passed</b> needs nothing further. This is the review surface the
        merchant banker signs off on.</div>
      <div className="btnrow">
        <button className="btn" disabled={busy} onClick={run}>{busy ? "Checking…" : "Re-run checks"}</button>
      </div>
      {res && (
        <>
          <div style={{ marginTop: 16 }}>
            <div className="verdict" style={{ color: vColor!, borderColor: vColor! + "66",
                 background: vColor! + "14" }}>{res.summary.verdict}</div>
          </div>
          {openQuestions > 0 && (
            <div className="diligence-cta">
              <span>
                <b>{openQuestions} open question{openQuestions === 1 ? "" : "s"}</b> came out of these checks —
                they are answered in your Worklist, field by field, not here.
              </span>
              <button type="button" className="btn" onClick={onGoToWorklist}>
                Open the Worklist →
              </button>
            </div>
          )}
          <div className="tiles">
            {(["RED", "NEEDS_INPUT", "AMBER", "GREEN", "INFO"] as Severity[]).map((s) => (
              <div className="tile" key={s}>
                <div className="n" style={{ color: SEV_COLOR[s] }}>{res.summary.counts[s]}</div>
                <div className="l">{TILE_LABEL[s]}</div>
              </div>
            ))}
          </div>
          {cats.map((c) => grouped(c).length > 0 && (
            <div key={c}>
              <div className="catrow">{CAT_LABEL[c] ?? c}</div>
              {groupedSorted(c).map((f, i) => (
                <div className="finding" key={i}>
                  <div className="top">
                    <span className="pill" style={{ background: SEV_COLOR[f.severity] + "22", color: SEV_COLOR[f.severity] }}>
                      {SEV_LABEL[f.severity]}</span>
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

  // Restore a previously-drafted narrative once, on mount. A live draft is 3 sequential
  // calls against the model (~86s), and NarrativeStep unmounts on every studio step switch
  // (see DiligenceStep's comment above) — without this, looking at another step and coming
  // back means paying that 86s again for nothing. run() below overwrites this naturally
  // whenever "Draft with AI" or "Adversarial test" is clicked, so no extra invalidation is
  // needed here — only a wholesale new issuer (IssuerStep's clearDownstreamCaches) clears it.
  useEffect(() => {
    (async () => {
      try {
        const saved = JSON.parse((await restoreKV(DRAFT_KEY)) || "null");
        if (saved?.narrative) setRes(saved.narrative);
      } catch {}
    })();
  }, []);

  const run = (adversarial: boolean) => guard(async () => {
    setBusy(adversarial ? "adv" : "draft"); setSel(null);
    try {
      const r = await api.narrativeDraft(issuer, adversarial);
      setRes(r);
      persistCacheField("narrative", r);
    }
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
      {busy && (
        // Draft with AI is 3 sequential live sections against a real model — tens of
        // seconds, not the near-instant mock. Without this, the only sign anything is
        // happening was the button's own label ("Drafting…") — everything else on the
        // page stayed exactly as it was, which reads as frozen, not working.
        <Working stages={[...STAGES.narrative]} />
      )}
      {res && (
        <>
          {res.generatedBy.degradedFrom && (
            <div className="advnote">⚠ {res.generatedBy.degradedFrom} failed on this call
              ({res.generatedBy.degradedReason ?? "no reason given"}) — this draft fell back to the
              deterministic mock drafter. Figures are still real and sourced; the prose is not
              AI-drafted.</div>
          )}
          {res.adversarial && <div className="advnote">⚠ Adversarial mode: fabricated figures were planted into the
            draft to demonstrate the guardrail. The audit below catches them — in production these would block the draft.</div>}
          {res.sections.map((s) => <NarrativeSectionView key={s.section} s={s} onPick={setSel} />)}
          {sel && (
            <div className="provpop">
              <div className="provpop-hd">Provenance</div>
              <div className="provpop-v">{sel.text}</div>
              <div className="provpop-l">{sel.label}</div>
              <div className="provpop-s">{humanisePath(sel.source || "")}</div>
              {/* The exact field path still matters to a banker checking the trail,
                  so it stays — as a footnote, not as the headline. */}
              <div className="provpop-path" title="The exact field this came from">
                field: <code>{sel.source}</code>
              </div>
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
                title={seg.kind === "sourced"
                  ? humanisePath(seg.source || "") : UNSOURCED_HINT}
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

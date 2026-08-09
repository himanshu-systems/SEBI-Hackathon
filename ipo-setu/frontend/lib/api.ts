// Typed client for the IPO Setu FastAPI backend.
// 127.0.0.1, not localhost: localhost resolves to ::1 first on Windows and uvicorn binds IPv4, so every call pays a ~2s IPv6 connect timeout first.
import { restoreKV } from "./storage";

const BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8471";

export type Severity = "RED" | "NEEDS_INPUT" | "AMBER" | "GREEN" | "INFO";
export interface Finding {
  rule_id: string; category: string; severity: Severity;
  title: string; message: string; citation: string; fields: string[];
}
export interface ValidationResult {
  summary: { counts: Record<Severity, number>; verdict: string; total: number };
  findings: Finding[];
}
export interface AiStatus {
  provider: string; model: string; live: boolean;
  // set only on a narrative draft's generatedBy when the configured provider failed on
  // that specific call and the response fell back to the deterministic mock drafter
  degradedFrom?: string; degradedReason?: string;
}
export interface Period {
  periodId: string; kind: string; label?: string;
  revenueFromOperationsMn?: number | null; patMn?: number | null;
  netWorthMn?: number | null; equityShareCapitalMn?: number | null;
  totalBorrowingsMn?: number | null;
}
export interface ExtractionResult {
  basis: string; gaap?: string; periods: Period[];
  provenance: { source: string; extractedBy: AiStatus };
  checks: { period: string; check: string; ok: boolean }[];
}

export type SegKind = "plain" | "sourced" | "unsourced";
export interface Segment { kind: SegKind; text: string; factId?: string; source?: string; label?: string }
export interface NarrativePara { topic: string; text: string; segments: Segment[] }
export interface AuditFinding { literal: string; context: string; paragraph?: string }
export interface NarrativeAudit {
  sourced: number; unsourced: number; benign: number; provenanceGaps: string[];
  clean: boolean; verdict: string; findings: AuditFinding[];
}
export interface ProvItem { factId: string; value: string; label: string; source: string; count: number }
export interface NarrativeSection {
  section: string; title: string; paragraphs: NarrativePara[];
  provenance: ProvItem[]; audit: NarrativeAudit; generatedBy: AiStatus; adversarial: boolean;
}
export interface FactItem { id: string; label: string; value: string; source: string }
export interface NarrativeResult {
  generatedBy: AiStatus; adversarial: boolean; factSheet: FactItem[]; sections: NarrativeSection[];
}

export type ReviewStatus = "pending" | "in_review" | "approved" | "flagged";
export interface ReviewComment { author: string; text: string; at: string }
export interface ReviewSectionItem {
  id: string; num: number; title: string; group: string; status: ReviewStatus;
  comments: ReviewComment[]; updatedAt: string | null; updatedBy: string | null;
}
export interface ChecklistItem {
  id: string; text: string; citation: string; checked: boolean; checkedBy: string | null; checkedAt: string | null;
}
export interface AuditEntry { at: string; actor: string; action: string; detail: string }
export interface ReviewGate {
  ready: boolean; blockers: string[]; approved: number; flagged: number; pending: number;
  sectionsTotal: number; checklistDone: number; checklistTotal: number; redFindings: number;
  needsInput?: number;
}
export interface ReviewSession {
  id: string; issuer: string; cin: string | null; docType: string; createdAt: string;
  sections: ReviewSectionItem[]; checklist: ChecklistItem[]; validation: ValidationResult;
  audit: AuditEntry[]; gate: ReviewGate; certifiedBy?: string; certifiedAt?: string;
}

export type EvidenceKind = "certificate" | "consent" | "agreement" | "document";
export type EvidenceStatus = "not_started" | "requested" | "received" | "not_applicable";
export interface EvidenceRecord {
  status?: EvidenceStatus; dateOfIssue?: string | null; udin?: string;
  issuedByName?: string; reference?: string; note?: string;
}
export interface EvidenceItem {
  id: string; kind: EvidenceKind; title: string; party: string; partyLabel: string;
  citation: string; backs: string[]; udinRequired: boolean; note: string;
  applicable: boolean; status: EvidenceStatus; record: EvidenceRecord;
}
export interface EvidenceSummary {
  total: number; applicable: number; received: number; requested: number;
  outstanding: number;
  /** Due at this filing stage. `later` items (RHP-stage consents and the like) are
   *  applicable but not yet owed, so `pctComplete` is received/dueNow — not
   *  received/applicable. Reporting it against `applicable` understates readiness. */
  dueNow: number; later: number; pctComplete: number;
}
export interface ExtractorKind {
  kind: string; group: string; label: string; evidenceId: string | null;
}
export interface ExtractionCheck { check: string; ok: boolean; detail?: string; period?: string }
export interface ExtractionFragment {
  kind: string; group: string;
  provenance: { source: string; extractedBy: AiStatus };
  checks?: ExtractionCheck[];
  [k: string]: any;
}
export interface WorkTask {
  id: string; kind: "collect" | "provide" | "write"; owner: string; title: string;
  how: string; source: string; supports?: string[]; rules?: string[];
  priority: number; evidenceId?: string; fields?: string[]; status?: string;
}
export interface WorkGroup { owner: string; label: string; internal: boolean; tasks: WorkTask[] }
export interface WorklistResult {
  /** `total` is what is STILL TO DO, not the grand total; `done` is what is already
   *  answered. They are independent counts — do not subtract one from the other. */
  summary: { done: number; total: number; collect: number; provide: number; write: number;
             yourTeam: number; outsideParties: number };
  groups: WorkGroup[];
}
export type PreviewBlock =
  | { kind: "section"; text: string }
  | { kind: "chapter"; num: number | null; text: string; raw: string }
  | { kind: "heading"; text: string; size: number }
  | { kind: "bar"; text: string }
  | { kind: "para"; text: string; bold: boolean; italic: boolean; align: string; size: number }
  | { kind: "note"; text: string; italic: boolean }
  | { kind: "table"; headers: string[]; rows: string[][] }
  | { kind: "asset"; label: string; owner: string }
  | { kind: "assetimage"; caption: string }
  | { kind: "break" };
export interface PreviewOutline { at: number; level: 0 | 1; num: number | null; title: string }
export interface PreviewResult { blocks: PreviewBlock[]; chapters: PreviewOutline[] }

export type AssetSource = "auto" | "company" | "intermediary" | "industry_report";
export type AssetStatus = "supplied" | "partial" | "generated" | "outstanding" | "not_applicable";
export interface AssetItem {
  id: string; kind: string; title: string; chapter: string;
  source: AssetSource; sourceLabel: string; owner: string | null;
  required: boolean; typical: string; note: string;
  applicable: boolean; supplied: number; expected: number | null; status: AssetStatus;
}
export interface AssetResult {
  summary: {
    total: number; applicable: number; generated: number; toCollect: number;
    supplied: number; partial: number; outstanding: number; requiredMissing: number;
    pctCollected: number; bySource: Record<string, number>;
  };
  sources: Record<string, string>;
  kinds: Record<string, string>;
  items: AssetItem[];
}

export interface EvidenceResult {
  summary: EvidenceSummary; parties: Record<string, string>; items: EvidenceItem[];
}

export class ApiError extends Error {
  constructor(message: string, public statusCode?: number) {
    super(message);
    this.name = 'ApiError';
  }
}

async function j<T>(path: string, opts?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(BASE + path, {
      headers: { "Content-Type": "application/json" }, ...opts,
    });
  } catch (networkErr: any) {
    // Network-level failures: DNS, connection refused, timeout, offline
    if (!navigator.onLine) {
      throw new ApiError("You appear to be offline. Please check your internet connection and try again.");
    }
    throw new ApiError(
      "Unable to reach the server. The service may be temporarily unavailable — please try again in a moment."
    );
  }
  if (!r.ok) {
    let detail: unknown = await r.text();
    try { detail = JSON.parse(detail as string); } catch {}
    const d: any = (detail as any)?.detail ?? detail;
    // The backend's one structured error shape (schema validation) — read it as a
    // sentence instead of dumping the raw {schemaError, path} JSON at the user. This
    // is what a 422 usually IS here, so it takes priority over the generic 422 mapping
    // below.
    if (d && typeof d === "object" && typeof d.schemaError === "string") {
      const where = Array.isArray(d.path) && d.path.length ? d.path.join(" → ") : "the issuer data";
      throw new ApiError(`${where}: ${d.schemaError}`, r.status);
    }
    const raw = typeof d === "string" ? d : JSON.stringify(d);
    // Map HTTP status codes to user-friendly messages
    if (r.status === 502 || r.status === 503 || r.status === 504) {
      throw new ApiError("The server is temporarily unavailable. Please try again in a few moments.", r.status);
    }
    if (r.status === 429) {
      throw new ApiError("Too many requests — please wait a moment and try again.", r.status);
    }
    if (r.status === 422) {
      throw new ApiError(`Validation error: ${raw}`, r.status);
    }
    throw new ApiError(raw || "Something went wrong. Please try again.", r.status);
  }
  return r.json() as Promise<T>;
}

export const api = {
  aiStatus: () => j<AiStatus>("/api/ai/status"),
  demo: () => j<any>("/api/demo"),
  blank: () => j<any>("/api/blank"),
  validate: (issuer: any) => j<ValidationResult>("/api/validate", { method: "POST", body: JSON.stringify(issuer) }),
  worklist: (issuer: any) => j<WorklistResult>("/api/worklist", { method: "POST", body: JSON.stringify(issuer) }),
  evidence: (issuer: any) => j<EvidenceResult>("/api/evidence", { method: "POST", body: JSON.stringify(issuer) }),
  extractKinds: () => j<{ kinds: ExtractorKind[] }>("/api/extract/kinds"),
  extract: (kind: string, body: { text?: string; pdfBase64?: string }) =>
    j<ExtractionFragment>(`/api/extract/${kind}`, { method: "POST", body: JSON.stringify(body) }),
  extractFinancials: (text: string) =>
    j<ExtractionResult>("/api/extract/financials", { method: "POST", body: JSON.stringify({ text }) }),
  extractFinancialsPdf: (pdfBase64: string) =>
    j<ExtractionResult>("/api/extract/financials", { method: "POST", body: JSON.stringify({ pdfBase64 }) }),
  narrativeDraft: (issuer: any, adversarial = false) =>
    j<NarrativeResult>("/api/narrative/draft" + (adversarial ? "?adversarial=true" : ""),
      { method: "POST", body: JSON.stringify(issuer) }),
  async generateDap(issuer: any, ai = false): Promise<Blob> {
    const r = await fetch(BASE + "/api/generate/dap" + (ai ? "?ai=true" : ""), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(issuer),
    });
    if (!r.ok) throw new Error(await r.text());
    return r.blob();
  },
  async generateProspectus(issuer: any, ai = false): Promise<Blob> {
    const r = await fetch(BASE + "/api/generate/prospectus" + (ai ? "?ai=true" : ""), {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(issuer),
    });
    if (!r.ok) throw new Error(await r.text());
    return r.blob();
  },
  /** What images the document needs, and who actually supplies each one. */
  assets: (issuer: any) => j<AssetResult>("/api/assets",
    { method: "POST", body: JSON.stringify(issuer) }),
  /** The prospectus as structured blocks. Same chapter functions as
   *  generateProspectus, recorded instead of written — see backend
   *  tests/preview_matches_docx.py, which asserts the two agree string for string. */
  previewProspectus: (issuer: any, ai = false) =>
    j<PreviewResult>("/api/preview/prospectus" + (ai ? "?ai=true" : ""),
      { method: "POST", body: JSON.stringify(issuer) }),
  reviewInit: (issuer: any) =>
    j<ReviewSession>("/api/review/init", { method: "POST", body: JSON.stringify(issuer) }),
  reviewSection: (sid: string, sectionId: string, body: { status?: ReviewStatus; comment?: string; actor?: string }) =>
    j<ReviewSession>(`/api/review/${sid}/section/${sectionId}`, { method: "POST", body: JSON.stringify(body) }),
  reviewChecklist: (sid: string, itemId: string, checked: boolean, actor: string) =>
    j<ReviewSession>(`/api/review/${sid}/checklist/${itemId}`, { method: "POST", body: JSON.stringify({ checked, actor }) }),
  reviewCertify: (sid: string, actor: string) =>
    j<ReviewSession>(`/api/review/${sid}/certify`, { method: "POST", body: JSON.stringify({ actor }) }),
};

/** localStorage key the Studio wizard persists its draft under (app/studio/page.tsx).
 *  Also carries two step-scoped result caches as extra top-level keys on the same JSON
 *  object — `narrative` (NarrativeStep's drafted result) and `diligence` (DiligenceStep's
 *  validation result) — written directly by those components since both unmount on every
 *  studio step switch and would otherwise lose an expensive result (narrative drafting is
 *  ~86s against a live model) for nothing. Both are cleared by IssuerStep's load()/startBlank()
 *  whenever a wholesale new issuer is loaded — a cached result computed against a different
 *  issuer would be actively wrong to show, not just stale. */
export const DRAFT_KEY = "ipo-studio-draft";

/** localStorage key documents/page.tsx persists its per-slot upload/extraction history
 *  under (the `Version[]` list — metadata and extraction results only, never raw file
 *  bytes). Kept as its own key rather than folded into DRAFT_KEY since it isn't part of
 *  the issuer record itself, but invalidated alongside DRAFT_KEY's narrative/diligence
 *  caches: the studio's IssuerStep clears it whenever a wholesale new issuer is loaded,
 *  since a version list of extracted fragments is only valid for the issuer it was read
 *  against. */
export const DOCS_VERSIONS_KEY = "ipo-studio-documents-versions";

/** localStorage key assets/page.tsx persists its per-slot attached filenames under
 *  (`Record<string, string[]>`). Same rationale and invalidation as DOCS_VERSIONS_KEY. */
export const ASSETS_ATTACHED_KEY = "ipo-studio-assets-attached";

/** The issuer currently being worked on in the Studio, if one has been saved there,
 *  else the bundled demo issuer. Every page outside the Studio (Dashboard, Findings,
 *  Documents, Images, Preview) should load through this — calling api.demo() directly
 *  ignores whatever the user actually built and always shows the demo company.
 *  `fromDraft` tells the caller which one it got, for a label ("demo issuer" vs. not). */
export async function loadIssuer(): Promise<{ issuer: any; fromDraft: boolean }> {
  try {
    const saved = JSON.parse((await restoreKV(DRAFT_KEY)) || "null");
    if (saved?.issuer) return { issuer: saved.issuer, fromDraft: true };
  } catch {}
  const demo = await api.demo();
  return { issuer: demo.issuer ?? demo, fromDraft: false };
}

export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
}

export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result)); // data: URL — backend strips the prefix
    r.onerror = reject;
    r.readAsDataURL(file);
  });
}

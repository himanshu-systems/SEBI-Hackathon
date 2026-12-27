// The server's answers as types, and one function for each question to it.
// What the company's files say is in library.ts, the law and free questions in law.ts, the draft in draft.ts.
import { call, mine } from "./http";

export { ApiError, said } from "./http";
export { DRAFT_KEY, ASSETS_ATTACHED_KEY, loadIssuer } from "./draft";

export type Severity = "RED" | "NEEDS_INPUT" | "AMBER" | "GREEN" | "INFO";
export interface Finding {
  rule_id: string; category: string; severity: Severity;
  title: string; message: string; citation: string; fields: string[];
  /** The provisions it rests on, as the law library names them: "icdr-2018#Reg 229(2)". */
  refs?: string[];
}
export interface ValidationResult {
  summary: { counts: Record<Severity, number>; verdict: string; total: number };
  findings: Finding[];
}
export interface AiStatus {
  provider: string; model: string; live: boolean;
  /** Set when the AI that was asked did not answer and the program's own drafter wrote the text. */
  degradedFrom?: string; degradedReason?: string;
}
export type SegKind = "plain" | "sourced" | "unsourced";
export interface Segment { kind: SegKind; text: string; factId?: string; source?: string; label?: string }
/** `raw` carries {{factId}} in place of each figure. That is what is kept once a person accepts the text,
 *  so the document always prints today's figure. */
export interface NarrativePara { topic: string; text: string; raw: string; segments: Segment[] }
export interface AuditFinding { literal: string; context: string; paragraph?: string }
export interface LeftOut { text: string; why: string; planted?: boolean }
export interface ToConfirm { text: string; why: string; basis?: string }
export interface NarrativeAudit {
  sourced: number; unsourced: number; benign: number; provenanceGaps: string[];
  clean: boolean; verdict: string; findings: AuditFinding[];
}
export interface ProvItem { factId: string; value: string; label: string; source: string; count: number }
export interface NarrativeSection {
  section: string; title: string; paragraphs: NarrativePara[];
  provenance: ProvItem[]; audit: NarrativeAudit; generatedBy: AiStatus; adversarial?: boolean;
  /** Sentences that failed a check. They are not in the text. */
  leftOut: LeftOut[];
  /** Sentences that are in the text and rest on something only the company can confirm. */
  toConfirm: ToConfirm[];
  /** Risk factors this adds to the ones the company recorded itself. */
  adds?: boolean; added?: string[];
}
export interface FactItem { id: string; label: string; value: string; source: string }
export interface NarrativeResult {
  generatedBy: AiStatus; adversarial: boolean; factSheet: FactItem[]; sections: NarrativeSection[];
  /** False sentences put in on purpose, to show the checks at work. */
  planted?: { count: number; caught: number };
}

export type ReviewStatus = "pending" | "in_review" | "approved" | "flagged";
export interface ReviewComment { author: string; text: string; at: string }
export interface ReviewSectionItem {
  id: string; num: number; title: string; group: string; status: ReviewStatus;
  comments: ReviewComment[]; updatedAt: string | null; updatedBy: string | null;
  /** The text changed after it was approved, so it needs another look. */
  changed?: boolean;
}
export interface ChecklistItem {
  id: string; text: string; ref?: string; citation: string; checked: boolean; checkedBy: string | null; checkedAt: string | null;
  findings?: { rule_id: string; severity: Severity; title: string }[];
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
  audit: AuditEntry[]; gate: ReviewGate; certifiedBy?: string | null; certifiedAt?: string | null;
  /** The regulations as amended up to this day are what the draft was checked against. */
  lawAsOn?: string;
  /** False when an entry of the record was changed after it was written. */
  recordIntact: boolean;
  /** Provisions SEBI has changed and nobody here has read yet. */
  lawChanges: { source: string; title: string; on: string; why: string; refs: string[] }[];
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
  /** False for what is needed only with a later version of the document, which `stageLabel` names. */
  dueNow: boolean; stageLabel: string;
}
export interface EvidenceSummary {
  total: number; applicable: number; received: number; requested: number;
  outstanding: number;
  /** Due at this filing stage. `later` items (RHP-stage consents and the like) are
   *  applicable but not yet owed, so `pctComplete` is received/dueNow — not
   *  received/applicable. Reporting it against `applicable` understates readiness. */
  dueNow: number; later: number; pctComplete: number;
}
export interface WorkTask {
  id: string; kind: "collect" | "provide" | "write"; owner: string; title: string;
  how: string; source: string; supports?: string[]; rules?: string[];
  priority: number; evidenceId?: string; fields?: string[]; status?: string;
  /** What exactly is asked, each with the places where it is answered. */
  asks?: { rule: string; severity: Severity; message: string; fields: string[] }[];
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

const post = <T>(path: string, json: unknown, timeoutMs?: number) => call<T>(path, { json, timeoutMs });
/** Writing is slow with a real AI: several long answers one after the other. */
const LONG = 600_000;

export const api = {
  aiStatus: () => call<AiStatus>("/api/ai/status"),
  demo: () => call<any>("/api/demo"),
  blank: () => call<any>("/api/blank"),
  validate: (issuer: any) => post<ValidationResult>("/api/validate", issuer),
  worklist: (issuer: any) => post<WorklistResult>("/api/worklist", issuer),
  evidence: (issuer: any) => post<EvidenceResult>("/api/evidence", issuer),
  narrativeDraft: (issuer: any, adversarial = false) =>
    post<NarrativeResult>("/api/narrative/draft" + (adversarial ? "?adversarial=true" : ""), issuer, LONG),
  /** Text a person wrote or changed, held against the company's data. No AI takes part. */
  narrativeCheck: (issuer: any, section: string, paragraphs: { topic: string; text: string }[]) =>
    post<NarrativeSection>("/api/narrative/check", { issuer, section, paragraphs }),
  generateDap: (issuer: any, ai = false) => document("dap", issuer, ai),
  generateProspectus: (issuer: any, ai = false) => document("prospectus", issuer, ai),
  /** What images the document needs, and who actually supplies each one. */
  assets: (issuer: any) => post<AssetResult>("/api/assets", issuer),
  /** The prospectus as structured blocks. Same chapter functions as
   *  generateProspectus, recorded instead of written: see backend
   *  tests/preview_matches_docx.py, which asserts the two agree string for string. */
  previewProspectus: (issuer: any, ai = false) =>
    post<PreviewResult>("/api/preview/prospectus" + (ai ? "?ai=true" : ""), issuer, ai ? LONG : 120_000),
  reviewInit: (issuer: any, reset = false) =>
    mine<ReviewSession>("/api/review/init" + (reset ? "?reset=true" : ""), { json: issuer, timeoutMs: 120_000 }),
  reviewSection: (sid: string, sectionId: string, body: { status?: ReviewStatus; comment?: string; actor?: string }) =>
    mine<ReviewSession>(`/api/review/${sid}/section/${sectionId}`, { json: body }),
  reviewChecklist: (sid: string, itemId: string, checked: boolean, actor: string) =>
    mine<ReviewSession>(`/api/review/${sid}/checklist/${itemId}`, { json: { checked, actor } }),
  /** Sends the data as it is now, so what is certified is what will be filed. */
  reviewCertify: (sid: string, actor: string, issuer: any) =>
    mine<ReviewSession>(`/api/review/${sid}/certify`, { json: { actor, issuer }, timeoutMs: 120_000 }),
};

const document = (kind: "dap" | "prospectus", issuer: any, ai: boolean) =>
  call<Blob>(`/api/generate/${kind}${ai ? "?ai=true" : ""}`, { json: issuer, timeoutMs: ai ? LONG : 180_000 }, (r) => r.blob());

export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = window.document.createElement("a");
  a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);         // some browsers start reading only after the click has returned
}

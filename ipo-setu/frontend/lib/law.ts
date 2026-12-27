// The law: what is in force, what is about to change, and questions about both and about the company's own files.
import { call, perhapsMine } from "./http";
import type { Severity, Finding } from "./api";

export type LawStatus = "in_force" | "approved" | "proposed" | "notes";
/** Only a text in force can fail a draft. The others are always marked as what they are. */
export const STATUS: Record<LawStatus | "document", { label: string; tone: "green" | "amber" | "neutral" | "accent" }> = {
  in_force: { label: "In force", tone: "green" },
  approved: { label: "Decided, not yet law", tone: "amber" },
  proposed: { label: "Proposal, not law", tone: "amber" },
  notes: { label: "Our notes, not law", tone: "neutral" },
  document: { label: "Your file", tone: "accent" },
};

export interface Amendment { note: number; action: string; by: string; wef: string; prior?: string; priorWords?: string }
export interface Change {
  id: string; decision: string; decided: string; title: string; now: string; then: string; quote: string;
  affects: string[]; sets: Record<string, number | null>; topic: string; note?: string; notified: boolean;
}
export interface LawNumber {
  id: string; name: string; value: number | null; unit: string; basis?: string; source: string; ref?: string; quote: string;
  from: string; provision: string; approvedBy?: string; then?: number | null; changes?: string; before?: number | null; note?: string;
}

/* ------------------------------------------------------------------- questions */

export interface AnswerSource {
  n: number; kind: "law" | "document"; id: number; title: string; short: string; ref: string; heading: string;
  status: LawStatus | "document"; asOf?: string; page: number; link?: string; url?: string; topic?: string; amendments?: Amendment[];
  text: string;
  /** Which characters of `text` answer the question. */
  quote: [number, number][];
  doc?: string; pages?: number[]; find?: string; language?: string;
}
export interface DraftAnswer { path: string; section: string; of: string; value: unknown; label: string; also: string; score: number; shown: string }
export interface Written {
  sentences: { text: string; source: number; quote: string; at: number; notYetLaw?: boolean; page?: number; find?: string }[];
  missing: string; dropped: { text: string; why: string }[]; engine: Engine; language: string;
  sources: { n: number; about: string; text: string }[];
}
export interface Engine { provider: string; model: string; live: boolean }
export interface Answer {
  question: string; language: string; understoodAs: string; status: "answered" | "not_covered"; why: string; note: string;
  leads: "law" | "documents" | "answers" | "coming";
  sources: AnswerSource[]; answers: DraftAnswer[]; numbers: LawNumber[]; coming: Change[]; checks: Finding[];
  written: Written | null; writtenProblem: string; engine: Engine; confidence: number; ms: number;
}
export type Where = "all" | "law" | "documents";

export const LANGUAGES: [string, string][] = [
  ["en", "English"], ["hi", "हिन्दी (Hindi)"], ["mr", "मराठी (Marathi)"], ["gu", "ગુજરાતી (Gujarati)"], ["bn", "বাংলা (Bengali)"],
  ["ta", "தமிழ் (Tamil)"], ["te", "తెలుగు (Telugu)"], ["kn", "ಕನ್ನಡ (Kannada)"], ["ml", "മലയാളം (Malayalam)"], ["pa", "ਪੰਜਾਬੀ (Punjabi)"], ["or", "ଓଡ଼ିଆ (Odia)"],
];
export const languageName = (code: string) => LANGUAGES.find(([c]) => c === code)?.[1] ?? "";

export const ask = (question: string, opts: { write: boolean; where: Where; replyIn: string; issuer?: any; docs?: string[] }, signal?: AbortSignal) =>
  perhapsMine<Answer>("/api/ask", { json: { question, ...opts }, signal, timeoutMs: opts.write ? 400_000 : 60_000 });

/* --------------------------------------------------------------------- the law */

export interface LawSource {
  id: string; title: string; short: string; kind: string; status: LawStatus; as_of: string; page: string; url: string; passages: number;
  latest: string; newer: boolean; problem: string;
}
export interface Passage {
  id: number; ref: string; refs: string[]; heading: string; text: string; page: number[]; kind: string;
  meta: { wef?: string; amendments?: Amendment[] };
  source: { id: string; title: string; short: string; status: LawStatus; as_of: string; url: string; page: string };
}
export interface Provision { passages: Passage[]; numbers: LawNumber[]; coming: Change[]; checks: { rule_id: string; category: string; citation: string; title: string; refs: string[] }[] }
export interface Edit { context: string; before: string; after: string; rest: string }
export interface Impact {
  source: string; title: string; from: string; to: string; page: string; readAt: string; adoptedAt?: string; adoptedBy?: string;
  provisions: { name: string; kind: "added" | "removed" | "changed"; refs: string[]; heading: string; page: number; sme: boolean; edits: Edit[]; rules: string[] }[];
  numbers: { id: string; name: string; unit: string; value: number | null; ref: string; quote: string; suggested: number | null; suggestedQuote: string; effective: string }[];
  rules: string[]; sme: number;
}
export interface Updates {
  checkedAt: string; problem: string;
  sources: Record<string, { latest: string; title: string; page: string; newer: boolean; problem: string }>;
  news: { kind: string; date: string; title: string; url: string; new: boolean }[];
  impact: Record<string, Impact>; log: { at: string; by: string; what: string }[];
  inDoubt: { source: string; title: string; refs: string[]; on: string; why: string }[];
  checking: boolean; canApprove: boolean; watching: boolean;
}
export interface RegimeRow {
  ruleId: string; title: string; refs: string[]; now: { severity: Severity | null; message: string }; then: { severity: Severity | null; message: string };
  effect: "easier" | "harder" | "different"; changes: string[];
}
export interface RegimeComparison { rows: RegimeRow[]; transition: { days: number; quote: string }; counts: Record<RegimeRow["effect"], number> }

const admin = (key: string) => ({ "X-Admin-Key": key });
export const law = {
  sources: () => call<{ checkedAt: string; problem: string; sources: LawSource[] }>("/api/law/sources"),
  numbers: () => call<{ numbers: LawNumber[]; approvals: { id: string; at: string; by: string }[] }>("/api/law/numbers"),
  changes: () => call<{ changes: Change[]; transition: { days: number; quote: string } }>("/api/law/changes"),
  provision: (source: string, ref: string) => call<Provision>(`/api/law/provision?${new URLSearchParams({ source, ref })}`),
  compare: (issuer: any) => call<RegimeComparison>("/api/law/compare", { json: issuer }),
  updates: () => call<Updates>("/api/law/updates"),
  checkNow: () => call<{ started: boolean; checkedAt: string }>("/api/law/updates/check", { method: "POST" }),
  adopt: (source: string, by: string, key: string) => call(`/api/law/updates/${encodeURIComponent(source)}/adopt`, { json: { by }, headers: admin(key) }),
  approve: (id: string, body: { value: number | null; effective: string; quote: string; source: string; by: string }, key: string) =>
    call(`/api/law/numbers/${encodeURIComponent(id)}`, { json: body, headers: admin(key) }),
};

export const quantity = (v: number | null | undefined, unit: string): string => {
  if (v === null || v === undefined) return "No longer applies";
  const n = v.toLocaleString("en-IN", { maximumFractionDigits: 4 });
  return unit.startsWith("₹") ? `₹${n}${unit.slice(1)}` : unit === "%" ? `${n}%` : `${n} ${unit}`;
};

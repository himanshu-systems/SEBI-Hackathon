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

export interface Amendment {
  note: number; action: string; by?: string; wef?: string;
  /** What stood there before: the whole clause, or only some words of it. */
  prior?: string; priorWords?: string;
  /** The place, when it is not the passage itself, and the last day of something that applied only for a time. */
  at?: string; until?: string;
}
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
  leads: "law" | "documents" | "answers" | "coming" | "notes";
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
export interface Provision {
  /** The provision as it is written here. `absent` is what was asked for, when that very clause does not exist. */
  ref: string; absent: string;
  /** Set when it was taken out of the law. */
  omitted: { ref: string; wef: string; by: string; prior: string; before: string; after: string } | null;
  before: string; after: string; whole: string;
  passages: Passage[]; numbers: LawNumber[]; coming: Change[]; checks: { rule_id: string; category: string; citation: string; title: string; refs: string[] }[];
}
export interface Part { title: string; provisions: { ref: string; title: string }[] }
export interface Chapter { title: string; parts: Part[] }

/** The contents as a reader looks for them: every chapter once, with its parts. A schedule may come in pieces, and rules
 *  that stand under no heading are called by the first and the last. */
export function chapters(parts: Part[]): Chapter[] {
  const all: Chapter[] = [];
  for (const { title, provisions } of parts) {
    if (!provisions.length) continue;
    const [top, ...under] = title.split(" > ");
    const first = provisions[0].ref, last = provisions[provisions.length - 1].ref, kind = /^(Reg|Rule) (\S+)$/.exec(first);
    const name = top || (kind && last !== first ? `${kind[1] === "Reg" ? "Regulations" : "Rules"} ${kind[2]} to ${last.replace(/^\w+ /, "")}` : first.split(",")[0]);
    let chapter = all.find((c) => c.title === name);
    if (!chapter) all.push((chapter = { title: name, parts: [] }));
    const part = chapter.parts.find((p) => p.title === under.join(" > "));
    if (part) part.provisions = [...part.provisions, ...provisions]; else chapter.parts.push({ title: under.join(" > "), provisions });
  }
  return all;
}
const words = (s: string) => s.toLowerCase().replace(/\bregulations?\b/g, "reg").replace(/\bsch\b\.?/g, "schedule").split(/[^\p{L}\p{N}\p{M}]+/u).filter(Boolean);
const inside = (outer: string, ref: string) => ref.startsWith(outer) && /^[(,]/.test(ref.slice(outer.length));
/** The entry of the contents that a provision belongs to: "Reg 230" for "Reg 230(1)(g)". */
export function entryOf(all: Chapter[], ref: string): string {
  const refs = all.flatMap((c) => c.parts.flatMap((p) => p.provisions.map((x) => x.ref)));
  if (!ref || refs.includes(ref)) return ref;
  return refs.filter((r) => inside(r, ref)).sort((a, b) => b.length - a.length)[0] ?? refs.find((r) => inside(ref, r)) ?? "";
}
/** What is left when somebody types: provisions whose number, title or heading has every word typed, or its beginning. */
export function narrowed(all: Chapter[], typed: string): Chapter[] {
  const wanted = words(typed.replace(/(\d[A-Z]*)\s*\(.*$/i, "$1"));
  const has = (s: string) => { const own = words(s); return wanted.every((w) => own.some((o) => o.startsWith(w))); };
  return all.map((c) => ({ ...c, parts: c.parts.map((p) => ({ ...p, provisions: p.provisions.filter((x) => has(`${x.ref} ${x.title} ${p.title} ${c.title}`)) })).filter((p) => p.provisions.length) }))
    .filter((c) => c.parts.length);
}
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
/** `differs` is what is left of a long message without the sentences that stand in both. */
export interface Said { severity: Severity | null | ""; message: string; differs?: string }
export interface RegimeRow {
  ruleId: string; title: string; refs: string[]; now: Said; then: Said;
  effect: "easier" | "harder" | "different"; changes: string[];
}
export interface RegimeComparison { rows: RegimeRow[]; transition: { days: number; quote: string }; counts: Record<RegimeRow["effect"], number> }

/** Where a provision is read on this site. `find` marks these words in it. */
export const lawLink = (source: string, ref: string, find = ""): string => `/law?${new URLSearchParams({ source, ref, ...(find ? { find } : {}) })}`;
/** "icdr-2018#Reg 229(2)", as the checks name what they rest on. */
export const refLink = (named: string): string => { const [source, ref] = named.split("#"); return lawLink(source, ref ?? ""); };

const admin = (key: string) => ({ "X-Admin-Key": key });
export const law = {
  sources: () => call<{ checkedAt: string; problem: string; sources: LawSource[] }>("/api/law/sources"),
  numbers: () => call<{ numbers: LawNumber[]; approvals: { id: string; at: string; by: string }[] }>("/api/law/numbers"),
  changes: () => call<{ changes: Change[]; transition: { days: number; quote: string } }>("/api/law/changes"),
  contents: (source: string) => call<{ parts: Part[] }>(`/api/law/contents?${new URLSearchParams({ source })}`),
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
  return unit.startsWith("₹") ? `₹${n}${unit.slice(1)}` : unit === "%" ? `${n}%` : `${n} ${v === 1 ? unit.replace(/s$/, "") : unit}`;
};

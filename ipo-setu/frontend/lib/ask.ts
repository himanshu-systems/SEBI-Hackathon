// Questions about the law, about the company's own files and about its draft, answered in one go.
import type { Finding } from "./api";
import { fullName } from "./clauses";
import { perhapsMine } from "./http";
import { capital, day } from "./humanise";
import { Amendment, Change, LawNumber, LawStatus, quantity, STATUS } from "./law";

export interface AnswerSource {
  n: number; kind: "law" | "document"; id: number; title: string; short: string; ref: string; heading: string;
  status: LawStatus | "document"; page: number; text: string;
  /** Which characters of `text` answer the question, counted as the server counts them. */
  quote: [number, number][];
  /** Of a text of the law. */
  source?: string; asOf?: string; link?: string; url?: string; topic?: string; amendments?: Amendment[];
  /** Of an uploaded file: where it is, and the words to mark on its page. */
  doc?: string; pages?: number[]; find?: string; language?: string;
}
/** A value of the draft. Without a `path` it was worked out from several. */
export interface DraftAnswer { path: string; section: string; of: string; value: unknown; label: string; score: number; shown: string }
export interface Sentence { text: string; source: number; quote: string; at: number; notYetLaw?: boolean; page?: number; find?: string }
export interface Written {
  sentences: Sentence[]; missing: string; dropped: { text: string; why: string }[]; engine: Engine; language: string;
  /** What the sentences rest on besides `Answer.sources`: checks, values of the draft, decided changes. */
  sources: { n: number; about: string; text: string }[];
}
export interface Engine { provider: string; model: string; live: boolean }
export interface Answer {
  question: string; language: string; understoodAs: string; status: "answered" | "not_covered"; why: string; note: string;
  leads: "law" | "documents" | "answers" | "coming" | "notes";
  sources: AnswerSource[]; answers: DraftAnswer[]; numbers: LawNumber[]; coming: Change[]; checks: Finding[];
  /** From when a decided change applies. Set when the answer rests on one. */
  transition: { days: number; quote: string } | null;
  written: Written | null; writtenProblem: string; engine: Engine; confidence: number; ms: number;
}
export type Where = "all" | "law" | "documents";
export const LONGEST = 600;

/** Every language in which a question is understood. */
export const LANGUAGES: [string, string][] = [
  ["en", "English"], ["hi", "हिन्दी (Hindi)"], ["mr", "मराठी (Marathi)"], ["gu", "ગુજરાતી (Gujarati)"], ["bn", "বাংলা (Bengali)"],
  ["ta", "தமிழ் (Tamil)"], ["te", "తెలుగు (Telugu)"], ["kn", "ಕನ್ನಡ (Kannada)"], ["ml", "മലയാളം (Malayalam)"], ["pa", "ਪੰਜਾਬੀ (Punjabi)"], ["or", "ଓଡ଼ିଆ (Odia)"],
];

export const ask = (question: string, opts: { write: boolean; where: Where; replyIn?: string; issuer?: any; docs?: string[] }, signal?: AbortSignal) =>
  perhapsMine<Answer>("/api/ask", { json: { question, ...opts }, signal, timeoutMs: opts.write ? 400_000 : 60_000 });

/** The page that answers this. The question stands behind the #, which never leaves the browser: what somebody asks about
 *  their company is in no web server's log. */
export const askLink = (question: string, where: Where = "all"): string =>
  `/ask#${new URLSearchParams({ q: question, ...(where === "all" ? {} : { in: where }) })}`;
export function askedIn(hash: string): { question: string; where: Where } {
  const got = new URLSearchParams(hash.replace(/^#/, "")), where = got.get("in");
  return { question: (got.get("q") ?? "").replace(/\s+/g, " ").trim().slice(0, LONGEST), where: where === "law" || where === "documents" ? where : "all" };
}

/** What a source is called: "ICDR, Regulation 236(1)", "SEBI Board, 22 Dec 2026, page 3", or the name of the file. A number alone
 *  would not say of which law it is. Our notes are called by their heading. */
export const nameOf = (s: AnswerSource): string =>
  s.kind === "document" ? s.title : s.ref ? `${s.short}, ${fullName(s.ref)}` : s.url ? `${s.short}, page ${s.page}` : s.heading.split(" > ").pop() || s.short;
/** Under which name the law page opens it. */
export const refOf = (s: AnswerSource): string => s.ref || (s.url ? `Page ${s.page}` : s.heading);

const clean = (s: string) => s.replace(/[ \t]+/g, " ").trim();
/** The answer as plain text, every quotation with its source: for a mail to the banker or the lawyer. */
export function asText(a: Answer): string {
  const out = [a.question, ""];
  for (const s of a.written?.sentences ?? []) out.push(`${s.text} [${s.source}]`);
  if (a.written) out.push("(Written by AI from the sources below.)", "");
  for (const v of a.answers) out.push(`${capital(v.label)}${v.of ? `, ${v.of}` : ""}: ${v.shown} (from the draft)`);
  for (const n of a.numbers) out.push(`${n.name}: ${quantity(n.value, n.unit)} (${fullName(n.provision)})`);
  if (a.answers.length || a.numbers.length) out.push("");
  for (const s of a.sources) {
    const said = [...s.text], words = s.quote.map(([from, to]) => clean(said.slice(from, to).join(""))).join(" … ");
    out.push(`[${s.n}] ${s.kind === "document" ? `${s.title}, page ${s.page}` : `${nameOf(s)}. ${s.title}${s.asOf ? `, as of ${day(s.asOf)}` : ""}`} (${STATUS[s.status].label})`, `“${words || clean(s.text)}”`, ...(s.url ? [s.url] : []), "");
  }
  for (const s of a.written?.sources ?? []) if (a.written!.sentences.some((x) => x.source === s.n)) out.push(`[${s.n}] ${s.about}`, `“${clean(s.text)}”`, "");
  for (const c of a.coming) out.push(`Decided on ${day(c.decided)}, not yet law: ${c.title}. Today: ${c.now} Decided: ${c.then}`);
  return out.join("\n").trim();
}

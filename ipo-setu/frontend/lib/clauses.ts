// How the words of a law are set out on a page: every line with its label "(a)" and how deep it stands, the quoted words
// marked, and the rows of a table as cells. Nothing here changes a word.

import { cellPlaces, isRow } from "./rows";

export interface Piece { text: string; marked: boolean }
export interface Line { depth: number; label: string; pieces: Piece[]; cells?: Piece[][] }

type Kind = "number" | "small" | "roman" | "capital" | "Roman";
const LABEL = /^(?:\(\s*(\d{1,3}[A-Z]{0,2}|[a-z]{1,4}|[A-Z]{1,5})\s*\)|(\d{1,3}[A-Z]?|[a-z]|[ivx]{2,5}|[A-Z])[.)](?=\s))\s*/;
const ROMAN = /^x{0,3}(?:ix|iv|v?i{0,3})$/;
const DIGIT: Record<string, number> = { i: 1, v: 5, x: 10 };

const roman = (s: string): number => {
  if (!s || !ROMAN.test(s)) return 0;
  return [...s].reduce((sum, c, i) => sum + (DIGIT[c] < (DIGIT[s[i + 1]] ?? 0) ? -DIGIT[c] : DIGIT[c]), 0);
};
/** a is 1, z is 26, aa is 27. */
const letter = (s: string): number => (new Set(s).size === 1 && s.length < 4 ? (s.length - 1) * 26 + s.charCodeAt(0) - 96 : 0);

/** The rows a label can belong to, with its place in each: "(i)" is the first of i, ii, iii or the ninth of a, b, c. */
function places(label: string): [Kind, number][] {
  const m = /^(\d+)([A-Z]*)$/.exec(label);
  if (m) return [["number", Number(m[1]) + (m[2] ? letter(m[2].toLowerCase()) / 100 : 0)]];
  const low = label.toLowerCase(), small = label === low;
  const all: [Kind, number][] = [[small ? "roman" : "Roman", roman(low)], [small ? "small" : "capital", letter(low)]];
  return all.filter(([, n]) => n > 0);
}

/** Says how deep each label stands, from the labels before it. A row goes on where it stopped; a label that begins a row
 *  of another kind stands one step deeper. */
export function depths(): (label: string) => number {
  type Rows = { kind: Kind; at: number }[];
  let rows: Rows = [], outside: Rows = [];                  // what an explanation stands inside of
  const stay = (i: number, at: number) => { rows = rows.slice(0, i + 1); rows[i] = { kind: rows[i].kind, at }; return i; };
  return (label) => {
    const can = places(label);
    if (!label || !can.length) { if (rows.length) outside = rows; rows = []; return 0; }
    const next = (of: Rows): [number, number] | null => {
      for (let i = of.length - 1; i >= 0; i--) for (const [kind, n] of can) if (of[i].kind === kind && n > of[i].at && n <= of[i].at + 1) return [i, n];
      return null;
    };
    const on = next(rows), back = on ? null : next(outside);
    if (on) return stay(...on);
    if (back) { rows = outside; outside = []; return stay(...back); }
    const first = can.find(([, n]) => n === 1);
    if (!first)                                             // something in between is not here, or was omitted
      for (let i = rows.length - 1; i >= 0; i--) for (const [kind, n] of can) if (rows[i].kind === kind) return stay(i, n);
    const [kind, at] = first ?? can[can.length - 1];
    rows = [...rows, { kind, at }];
    return rows.length - 1;
  };
}

/** The server counts characters, JavaScript counts halves of some of them. */
function places16(text: string, spans: [number, number][]): [number, number][] {
  if (!spans.length || !/[\ud800-\udbff]/.test(text)) return spans;
  const at = [0];
  for (const c of text) at.push(at[at.length - 1] + c.length);
  return spans.map(([a, b]) => [at[Math.min(a, at.length - 1)], at[Math.min(b, at.length - 1)]]);
}

function cut(text: string, from: number, spans: [number, number][]): Piece[] {
  const out: Piece[] = [];
  let i = 0;
  for (const [a, b] of spans) {
    const x = Math.max(a - from, i), y = Math.min(b - from, text.length);
    if (y <= x) continue;
    if (x > i) out.push({ text: text.slice(i, x), marked: false });
    out.push({ text: text.slice(x, y), marked: true });
    i = y;
  }
  if (i < text.length) out.push({ text: text.slice(i), marked: false });
  return out;
}

/** The lines of one or several passages that follow each other. An introduction which a later passage repeats to be
 *  understood on its own is shown once. */
export function lines(passages: { text: string; spans?: [number, number][] }[]): Line[][] {
  const deep = depths(), seen = new Set<string>();
  let depth = 0;
  return passages.map((p, k) => {
    const spans = [...places16(p.text, p.spans ?? [])].sort((a, b) => a[0] - b[0]);
    let at = 0;
    const raw = p.text.split("\n").map((text) => { const from = at; at += text.length + 1; return { text, from }; }).filter((l) => l.text.trim());
    let skip = 0;
    if (k) while (skip < raw.length - 1 && (seen.has(raw[skip].text) || /^.{100,150} … .{100,150}$/.test(raw[skip].text))) skip++;
    for (const l of raw) seen.add(l.text);
    return raw.slice(skip).map(({ text, from }) => {
      const pieces = cut(text, from, spans);
      if (isRow(text)) return { depth, label: "", pieces, cells: cellPlaces(text).map(([a, b]) => cut(text.slice(a, b), from + a, spans)) };
      const m = LABEL.exec(text), label = m ? m[1] ?? m[2] : "";
      if (m) depth = deep(label);
      else if (/^explanation/i.test(text)) { deep(""); depth = 0; }
      return { depth, label: m ? m[0].trim() : "", pieces: m ? cut(text.slice(m[0].length), from + m[0].length, spans) : pieces };
    });
  });
}

export const isMarked = (l: Line): boolean => l.pieces.some((p) => p.marked);

const FEW = 14;                                             // rows of a table that are still taken in at a glance
type Part = { text: string; spans: [number, number][] };
/** What is shown first of a passage that answers something: the whole lines in which the answer stands. A figure without its
 *  column heads says nothing, so a row brings its table, or the beginning of it and its neighbours. Lines that do not follow
 *  each other are separate parts. Nothing is marked when all that is shown is the answer. `proof` is what one sentence of an answer
 *  rests on: then that alone is marked, always, and nothing that was shown before goes away. */
export function excerpt(text: string, answer: [number, number][], proof: [number, number][] = []): { parts: Part[]; whole: boolean } {
  const spans = [...answer, ...proof], marks = proof.length ? proof : answer;
  let at = 0;
  const all = text.split("\n").map((line) => { const from = at, to = from + [...line].length; at = to + 1; return { line, from, to, row: isRow(line) }; })
    .filter((l) => /[\p{L}\p{N}]/u.test(l.line));           // not the empty ones, nor a row of dashes
  const said = all.map((l) => spans.some(([a, b]) => a < l.to && b > l.from)), keep = new Set<number>();
  all.forEach((l, i) => {
    if (said.includes(true) && !said[i]) return;
    keep.add(i);
    if (!l.row) return;
    let first = i, last = i;
    while (all[first - 1]?.row) first--;
    while (all[last + 1]?.row) last++;
    for (let k = first; k <= last; k++) if (last - first < FEW || k < first + 3 || Math.abs(k - i) < 3) keep.add(k);
  });
  const parts: Part[] = [];
  let shown = 0, marked = 0;
  all.forEach((l, i) => {
    if (!keep.has(i)) return;
    if (!keep.has(i - 1)) parts.push({ text: "", spans: [] });
    const part = parts[parts.length - 1], from = part.text ? [...part.text].length + 1 : 0;
    part.text += part.text ? `\n${l.line}` : l.line;
    shown += l.to - l.from;
    for (const [a, b] of marks) {
      const x = Math.max(a, l.from), y = Math.min(b, l.to);
      if (y > x) { part.spans.push([from + x - l.from, from + y - l.from]); marked += y - x; }
    }
  });
  if (!proof.length && marked >= 0.9 * shown) for (const p of parts) p.spans = [];
  return { parts, whole: keep.size === all.length };
}

/** The lines of exactly the clause somebody asked for: for "Reg 230(1)(g)" the line (g) below (1), with what belongs to
 *  it. Nothing when the whole provision was asked for, or when the clause cannot be told for certain. */
export function askedFor(all: Line[][], ref: string): Set<Line> {
  const m = /^(?:Reg|Rule) [\w-]+((?:\([^()]+\))+)$/.exec(ref), found = new Set<Line>();
  if (!m) return found;
  const flat = all.flat(), wanted = m[1].slice(1, -1).split(")(");
  let from = -1, to = flat.length;
  for (const w of wanted) {
    const at = flat.findIndex((l, i) => i > from && i < to && l.label.replace(/[().\s]/g, "") === w);
    if (at < 0) { if (w === wanted[0] && wanted.length > 1) continue; return found; }      // "(1)" may stand in an earlier passage
    from = at;
    const end = flat.findIndex((l, i) => i > at && l.label && l.depth <= flat[at].depth);
    if (end >= 0) to = Math.min(to, end);
  }
  if (from >= 0) for (let i = from; i < to; i++) found.add(flat[i]);
  return found.size < flat.length ? found : new Set();
}

/* -------------------------------------------------------------------- names */

export const fullName = (ref: string): string => ref.replace(/^Reg /, "Regulation ");
/** A chapter, a part, a schedule: a place in the text, not the title of a provision. */
const PLACE = /^(?:chapter|part|schedule|annexure|form)\b/i;
/** What stands over a provision: its chapter and part, its name, and its own title when it has one. A note is called by
 *  its last heading; pages and whole schedules have a name and no title. */
export function headingOf(passages: { heading: string }[], ref: string): { path: string[]; name: string; title: string } {
  const all = passages.map((p) => (p.heading ? p.heading.split(" > ") : []));
  const common = (all[0] ?? []).filter((_, i) => all.every((h) => h.slice(0, i + 1).join() === all[0].slice(0, i + 1).join()));
  if (ref.includes(" > ") || common.join(" > ") === ref) { const own = ref.split(" > "); return { path: own.slice(0, -1), name: own[own.length - 1], title: "" }; }
  const last = common[common.length - 1] ?? "";
  if (!last || PLACE.test(last) || PLACE.test(ref) || /^(?:Page|Amendment) /.test(ref)) return { path: common, name: fullName(ref), title: "" };
  return { path: common.slice(0, -1), name: fullName(ref), title: last };
}

/** Where these words stand in a text, however its lines are broken, as places the server counts too (characters). */
export function whereIn(text: string, words: string): [number, number][] {
  const w = words.trim().split(/\s+/).filter(Boolean).map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const m = w.length ? new RegExp(w.join("\\s+"), "iu").exec(text) : null;
  if (!m) return [];
  const from = [...text.slice(0, m.index)].length;
  return [[from, from + [...m[0]].length]];
}

const KEPT = new Set("IPO IPOs SME SMEs SEBI ICDR LODR SCRR ASBA QIP QIPs IDR IDRs FPO FPOs NCD GDR ADR SR REIT AIF UPI DRHP RHP CEO CFO KYC NRI NRIs HUF OFS QIB QIBs RII RIIs NII NIIs BSE NSE MSEI RBI SCSB SCSBs NBFC NBFCs RTA RTAs PAN ESOP ESOPs ISD KPI KPIs SCRA UDIN REITs InvIT InvITs AIFs".split(" "));
const NAMES: Record<string, string> = { INDIA: "India", INDIAN: "Indian", "INDIA’S": "India’s", GAZETTE: "Gazette" };
/** The law writes its headings in capitals. "PROMOTERS’ CONTRIBUTION" reads better as "Promoters’ contribution". */
export function calm(heading: string): string {
  return heading.split(" > ").map((whole) => {
    const part = whole.replace(/\s*\[?\bSee regulations?\s?\d.*$/i, "") || whole;   // the text itself says so too
    const m = /^((?:chapter|part|schedule|annexure|form)\s+[\w-]+\s*[:–-]\s*)?(.*)$/is.exec(part)!;
    const words = m[2], capitals = words.replace(/[^A-Z]/g, "").length, small = words.replace(/[^a-z]/g, "").length;
    if (capitals < 6 || capitals < small * 2) return part;
    let first = true;
    return (m[1] ?? "") + words.replace(/[A-Za-z][A-Za-z’'-]*/g, (w) => {
      const now = NAMES[w] ?? (KEPT.has(w) || (/^[IVX]+$/.test(w) && w.length > 1) ? w : w.toLowerCase());
      const out = first ? now[0].toUpperCase() + now.slice(1) : now;
      first = false;
      return out;
    });
  }).join(" > ");
}

/** What the law said before, without the drafting words around it: 'as under,- “(e) …”'. SEBI prints it in one run, so every
 *  clause gets its own line again. */
export const earlier = (prior: string): string => prior.replace(/^as(?:\s+under)?\b[\s,:–-]*/i, "").replace(/^[“"]+\s*(?=[“"])/, "")
  .replace(/([.;:]\s?[–—-]?(?:\s+(?:and|or))?)\s+(?=\((?:\d{1,2}[A-Z]?|[a-z]{1,4})\)\s)/g, "$1\n").trim();
/** "Security deposit 38. (1) The issuer shall …" as title and text. */
export function omittedText(prior: string, ref: string): { title: string; text: string } {
  const text = earlier(prior), number = /^(?:Reg|Rule) ([\w-]+)$/.exec(ref)?.[1];
  const m = number ? new RegExp(`^(\\p{Lu}[^.;:]{2,120}?)\\s+${number}\\.\\s*`, "u").exec(text) : null;
  return m ? { title: m[1], text: text.slice(m[0].length) } : { title: "", text };
}

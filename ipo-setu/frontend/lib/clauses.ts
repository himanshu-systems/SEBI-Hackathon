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
  let rows: { kind: Kind; at: number }[] = [];
  const stay = (i: number, at: number) => { rows = rows.slice(0, i + 1); rows[i] = { kind: rows[i].kind, at }; return i; };
  return (label) => {
    const can = places(label);
    if (!label || !can.length) { rows = []; return 0; }
    for (let i = rows.length - 1; i >= 0; i--)
      for (const [kind, n] of can) if (rows[i].kind === kind && n > rows[i].at && n <= rows[i].at + 1) return stay(i, n);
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

/* -------------------------------------------------------------------- names */

export const fullName = (ref: string): string => ref.replace(/^Reg /, "Regulation ");

const KEPT = new Set("IPO IPOs SME SMEs SEBI ICDR LODR SCRR ASBA QIP QIPs IDR IDRs FPO FPOs NCD GDR ADR SR REIT AIF UPI DRHP RHP CEO CFO KYC NRI HUF OFS QIB QIBs RII RIIs BSE NSE".split(" "));
/** The law writes its headings in capitals. "PROMOTERS’ CONTRIBUTION" reads better as "Promoters’ contribution". */
export function calm(heading: string): string {
  return heading.split(" > ").map((part) => {
    const m = /^((?:chapter|part|schedule|annexure|form)\s+[\w-]+\s*[:–-]\s*)?(.*)$/is.exec(part)!;
    const words = m[2], capitals = words.replace(/[^A-Z]/g, "").length, small = words.replace(/[^a-z]/g, "").length;
    if (capitals < 6 || capitals < small * 2) return part;
    let first = true;
    return (m[1] ?? "") + words.replace(/[A-Za-z][A-Za-z’'-]*/g, (w) => {
      const now = KEPT.has(w) || (/^[IVX]+$/.test(w) && w.length > 1) ? w : w.toLowerCase();
      const out = first ? now[0].toUpperCase() + now.slice(1) : now;
      first = false;
      return out;
    });
  }).join(" > ");
}

/** What the law said before, without the drafting words around it: 'as under,- “(e) …”' */
export const earlier = (prior: string): string => prior.replace(/^as(?:\s+under)?\b[\s,:–-]*/i, "").replace(/^[“"]+\s*(?=[“"])/, "").trim();

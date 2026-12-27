/* Places in the company's data, and how to read and change them so that the note of where each value came from
   stays true. Nothing in here knows about screens or the server. */

export type Steps = (string | number)[];

/** Places are written as text: people.directors[0].name, financials.periods[FY2025].patMn. A name in brackets
 *  is the entry of that name, `[*]` any entry. */
export const steps = (path: string): Steps =>
  [...path.matchAll(/([^.[\]]+)|\[([^\]]*)\]/g)].map((m) => (m[2] !== undefined && /^\d+$/.test(m[2]) ? Number(m[2]) : m[1] ?? m[2]));

const inBrackets = (path: Steps, i: number) =>
  typeof path[i] === "number" || !/^[\w*-]+$/.test(path[i] as string) || (path[i - 1] === "periods" && path[i - 2] === "financials");
export const written = (path: Steps): string =>
  path.reduce<string>((s, p, i) => (inBrackets(path, i) ? `${s}[${p}]` : s ? `${s}.${p}` : String(p)), "");

/** Entries of a list are found by number, a year by its short name, anything else by its name. -1: there is none. */
const keyIn = (o: any, s: string | number): string | number =>
  typeof s === "string" && Array.isArray(o) ? o.findIndex((e) => e?.periodId === s || e?.name === s) : s;

export const valueAt = (data: any, path: string | Steps): any =>
  (typeof path === "string" ? steps(path) : path).reduce<any>((o, s) => (o === null || o === undefined ? undefined : o[keyIn(o, s)]), data);

/** Nothing has been said. An empty list says "there are none", and 0 and "no" are answers too. */
export const isEmpty = (v: any): boolean =>
  v === undefined || v === null || v === "" || (typeof v === "object" && !Array.isArray(v) && Object.values(v).every(isEmpty));

/* ------------------------------------------------- where a value came from */

export interface Origin {
  source: "wizard" | "upload" | "derived" | "reviewer" | "demo";
  document?: string; documentRef?: string; page?: number; quote?: string; shown?: string; approvedAt?: string;
}
type Notes = Record<string, Origin>;
const notesOf = (data: any): Notes => data?.meta?.fieldProvenance ?? {};
const withNotes = (data: any, notes: Notes) => ({ ...data, meta: { ...data.meta, fieldProvenance: notes } });

/** The note on this place, or on what it is a part of. */
export function originOf(data: any, path: string): Origin | undefined {
  const p = steps(path), notes = notesOf(data);
  for (let n = p.length; n > 0; n--) {
    const o = notes[written(p.slice(0, n))];
    if (o) return o;
  }
}
const isAtOrBelow = (name: string, path: string) => name === path || name.startsWith(`${path}.`) || name.startsWith(`${path}[`);

/* --------------------------------------------------------------- changing */

const copied = (o: any, next: string | number) => (Array.isArray(o) ? [...o] : o && typeof o === "object" ? { ...o } : typeof next === "number" ? [] : {});

/** The data with one value typed by a person; `undefined` takes the value back, null says "there is none". Groups on the way are made when they
 *  are missing. What a file proved about this place no longer holds: the value is the person's now. Everything that is
 *  not touched stays the same object. */
export function withValue(data: any, path: string | Steps, value: any): any {
  const p = typeof path === "string" ? steps(path) : path;
  const next: any = { ...data };
  let o: any = next;
  for (let i = 0; i < p.length - 1; i++) {
    const k = keyIn(o, p[i]);
    if (k === -1) return data;                        // the entry has gone in the meantime
    o = o[k] = copied(o[k], p[i + 1]);
  }
  const last = keyIn(o, p[p.length - 1]);
  if (last === -1) return data;
  if (value !== undefined) o[last] = value;
  else if (Array.isArray(o)) o[last as number] = "";   // an emptied line of a list stays a line
  else delete o[last];

  const name = written(p);
  const notes = Object.fromEntries(Object.entries(notesOf(data)).filter(([k]) => !isAtOrBelow(k, name)));
  if (value === null || !isEmpty(value)) notes[name] = { source: "wizard", approvedAt: new Date().toISOString() };
  return withNotes(next, notes);
}

/** The notes on the entries of a list, renumbered. `to` gives the new number, or null when the entry goes. */
function renumbered(notes: Notes, path: string, to: (n: number) => number | null): Notes {
  const own = `${path}[`, out: Notes = {};
  for (const [k, v] of Object.entries(notes)) {
    const m = k.startsWith(own) ? /^(\d+)\](.*)$/s.exec(k.slice(own.length)) : null;
    const n = m ? to(Number(m[1])) : null;
    if (!m) out[k] = v;
    else if (n !== null) out[`${own}${n}]${m[2]}`] = v;
  }
  return out;
}

/** An entry that was taken out, with everything needed to put it back. */
export interface Removed { path: string; at: number; entry: any; notes: Notes }

/** Without one entry of a list. When the last one goes, the list goes too: "there are none" is an answer of its own. */
export function withoutEntry(data: any, path: string, i: number): { data: any; removed: Removed } {
  const list: any[] = valueAt(data, path) ?? [];
  const kept = list.filter((_, n) => n !== i);
  const notes = notesOf(data);
  const p = steps(path);
  const next = withValue(data, p, kept.length ? kept : undefined);
  return {
    data: withNotes(next, renumbered(notes, path, (n) => (n === i ? null : n > i ? n - 1 : n))),
    removed: { path, at: i, entry: list[i], notes: renumbered(notes, path, (n) => (n === i ? n : null)) },
  };
}

/** The entry back where it was. */
export function withEntry(data: any, { path, at, entry, notes }: Removed): any {
  const list: any[] = [...(valueAt(data, path) ?? [])];
  const i = Math.min(at, list.length);
  list.splice(i, 0, entry);
  const moved = renumbered(notesOf(data), path, (n) => (n >= i ? n + 1 : n));
  const own = Object.fromEntries(Object.entries(renumbered(notes, path, () => i)).filter(([k]) => isAtOrBelow(k, `${path}[${i}]`)));
  return withNotes(withValue(data, path, list), { ...moved, ...own });
}

/** A place as it was, with the notes on it, to be put back exactly. */
export interface Kept { path: string; value: any; notes: Notes }
export const kept = (data: any, path: string): Kept =>
  ({ path, value: valueAt(data, path), notes: Object.fromEntries(Object.entries(notesOf(data)).filter(([k]) => isAtOrBelow(k, path))) });
export function putBack(data: any, { path, value, notes }: Kept): any {
  const next = withValue(data, path, value);
  return withNotes(next, { ...Object.fromEntries(Object.entries(notesOf(next)).filter(([k]) => !isAtOrBelow(k, path))), ...notes });
}

/* ------------------------------------------------------------------ names */

const NAMES = ["name", "sellerName", "holderName", "approval", "term", "firmName", "party", "title", "heading", "particulars", "fact", "state", "location", "caseNumber", "month", "text"];
/** What an entry of a list is called by the people who filled it in. */
export function nameOf(entry: any): string {
  if (typeof entry === "string") return short(entry);
  const k = NAMES.find((x) => typeof entry?.[x] === "string" && entry[x].trim());
  return k ? short(entry[k]) : "";
}
const short = (s: string) => { const t = s.trim(); return t.length > 100 ? `${t.slice(0, 97).trimEnd()}…` : t; };

/** The years of the accounts, the latest first. */
export const yearsOf = (issuer: any): any[] =>
  [...(issuer?.financials?.periods ?? [])].filter((p) => p?.periodId).sort((a, b) => String(b.endDate ?? "").localeCompare(String(a.endDate ?? "")));

/** FY2025 as the documents print it: Fiscal 2025. A part of a year has its name in the data. */
export function yearName(id: string, data?: any): string {
  const p = data?.financials?.periods?.find((x: any) => x?.periodId === id);
  if (p?.shortLabel) return p.shortLabel;
  const end = p?.kind === "stub" && /^\d{4}-\d{2}-\d{2}$/.test(p.endDate ?? "") ? new Date(`${p.endDate}T00:00:00Z`) : null;
  if (!end) return id.replace(/^FY(\d{4})$/, "Fiscal $1");
  const months = (end.getUTCMonth() + 9) % 12 + 1;               // the year begins on April 1
  return `${months} ${months === 1 ? "month" : "months"} to ${end.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}`;
}

/* ============================================================================
   Field paths, said in English.
   ----------------------------------------------------------------------------
   Provenance is stored as the path into the issuer document —
   `financials.periods[FY2026].revenueFromOperationsMn`. That is exactly right for
   an audit trail and exactly wrong to show a founder, who reads it as a bug.

   These turn a path into the sentence a person would say, with the words the form
   uses for the same field (lib/fields). Nothing is invented: a segment nobody has
   words for is de-camel-cased rather than guessed at, so an unknown field degrades
   to "Revenue from operations" and never to silence.

   The raw path is still available — callers show it as secondary text — because a
   merchant banker checking the trail does want the exact field.
   ========================================================================== */
import { CHOICES, FIELDS, SHAPES } from "./fields";
import { nameOf, steps, valueAt, yearName } from "./paths";

/** The lists of the data model. */
const LISTS = new Set([...Object.keys(FIELDS), ...Object.keys(SHAPES)].flatMap((k) => [...k.matchAll(/\[\]/g)].map((m) => k.slice(0, m.index))));

/** A name for a field nobody has written words for: "preIssueShares" becomes "Pre issue shares". */
export function guess(key: string): string {
  const name = key.replace(/(Mn|Pct)$/, "").replace(/_/g, " ").replace(/([a-z0-9])([A-Z])/g, "$1 $2").trim().split(/\s+/)
    .map((x) => (/^[A-Z0-9]{2,}$/.test(x) ? x : x.toLowerCase())).join(" ");
  return name ? name[0].toUpperCase() + name.slice(1) : key;
}

const CASES: Record<string, string> = { criminal: "Criminal cases", tax: "Tax cases", statutory_regulatory: "Cases of authorities", sebi_exchange_disciplinary_5yr: "Disciplinary actions", material_civil: "Civil cases" };
/** An entry of a list by the name people know it by, or "Director 4" as long as it has none. */
export function entryName(list: string, entry: any, i: number): string {
  const one = FIELDS[list]?.one ?? "entry", called = `${one[0].toUpperCase()}${one.slice(1)}`;
  if (list.startsWith("legal.litigation") && CASES[entry?.category] && !entry.caseNumber) return `${CASES[entry.category]} ${entry.direction ?? "against"} ${(CHOICES[entry.entityClass] ?? "").replace(/^The /, "the ").toLowerCase()}`.trim();
  return nameOf(entry) || (entry?.date ? `${called} of ${day(entry.date)}` : `${called} ${i + 1}`);
}

export interface Called {
  /** What the field is called. */
  label: string;
  /** Which entry or year it belongs to, from the outside in: ["Ravi Shah"], ["Fiscal 2025"]. */
  of: string[];
  /** The part of the record it stands in: "Company details". */
  section: string;
  /** Its name in lib/fields. */
  key: string;
}

/** What a place in the data is called. With the data at hand, entries go by their names instead of their numbers. */
export function calledAt(path: string, data?: any): Called {
  const p = steps(path), of: string[] = [];
  let key = "", label = "", section = "";
  p.forEach((s, i) => {
    const next = key ? `${key}.${s}` : String(s);
    if (typeof s === "string" && (FIELDS[next] || !LISTS.has(key) && !mapped(key) && !YEAR.test(s))) {
      label = FIELDS[next]?.label ?? guess(s);
      key = SHAPES[next] ?? next;
      if (i === 0) section = label;
    } else if (typeof s === "number" || LISTS.has(key)) {
      if (s !== "*") {
        const year = key === "financials.periods" && typeof s === "string";
        const entry = data && valueAt(data, p.slice(0, i + 1));
        of.push(year ? yearName(s as string, data) : typeof s === "string" ? s : entryName(key, entry, s));
      }
      key = SHAPES[`${key}[]`] ?? `${key}[]`;
    } else {
      if (s !== "*") of.push(yearName(s, data));
      key = `${key}.*`;
    }
  });
  return { label, of, section, key };
}
const YEAR = /^(FY|STUB|\d+MFY)\d{4}$/;
/** Groups whose parts are years or lines of the accounts instead of fields. */
const MAPS = new Set(Object.keys(FIELDS).filter((k) => /(^|\.)(\w*ByPeriod|byPeriod|employees|orderBook|mdnaNotes|deploymentScheduleMn)$/.test(k)));
const mapped = (key: string) => MAPS.has(key);

/**
 * A field path as a sentence.
 *
 * `financials.periods[FY2026].revenueFromOperationsMn`
 *   → "Revenue from operations · Fiscal 2026 · from restated accounts"
 */
export function humanisePath(path: string, data?: any): string {
  if (!path) return "";
  // The program marks values it worked out rather than read, and names the fields it took.
  const calc = /^(?:computed|derived):\s*(.+)$/i.exec(path);
  if (calc) {
    const said = calc[1].replace(/ from financials\.periods\[([^\]]+)\]/g, (_, id) => ` for ${yearName(id, data)}`)
      .replace(/\b[a-z]\w*(?:\.\w+|\[[^\]]*\])+/g, (at) => { const c = calledAt(at, data); return [c.label, ...c.of].join(", "); })
      .replace(/\b(ebitda|pat|cagr)\b/g, (x) => ({ ebitda: "EBITDA", pat: "profit after tax", cagr: "yearly growth" } as Record<string, string>)[x])
      .replace(/ \/ /g, " as a share of ");
    return `Worked out from your figures: ${said[0].toLowerCase() === said[0] || /^[A-Z]{2}/.test(said) ? said : said[0].toLowerCase() + said.slice(1)}`;
  }
  const { label, of, section } = calledAt(path, data);
  return [label, ...of, ...(section && section !== label ? [`from ${section[0].toLowerCase()}${section.slice(1)}`] : [])].join(" · ") || path;
}

/** Short form for a chip: just the field and what it belongs to, no provenance clause. */
export function humaniseShort(path: string, data?: any): string {
  const { label, of } = calledAt(path, data);
  return [label, ...of].join(" · ") || path;
}

/** Title text for a figure the audit could not trace to any field. */
export const UNSOURCED_HINT =
  "This figure is not in your data — check it against the source document before filing.";

/** "registrar to the issue" as the first words of a line. */
export const capital = (s: string): string => s && s[0].toUpperCase() + s.slice(1);

/** A note from the server as a sentence of its own. */
export const sentence = (s: string): string => {
  const t = s.trim();
  return t && capital(t) + (/[.!?…”)]$/.test(t) ? "" : ".");
};

export const bytes = (n: number): string =>
  n < 1000 ? `${n} bytes` : n < 1_000_000 ? `${Math.round(n / 1000)} KB` : `${(n / 1_000_000).toFixed(n < 10_000_000 ? 1 : 0)} MB`;

export const count = (n: number, one: string, many = `${one}s`): string => `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

/** "25 Dec 2026", in the reader's own time zone for a moment, as printed for a plain date. */
export function day(when: string | number | null | undefined): string {
  if (!when) return "";
  const plain = typeof when === "string" && /^\d{4}-\d{2}-\d{2}$/.test(when);
  const d = new Date(typeof when === "number" ? when * 1000 : when);
  return isNaN(+d) ? String(when) : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", ...(plain ? { timeZone: "UTC" } : {}) });
}
export function moment(when: string | number | null | undefined): string {
  if (!when) return "";
  const d = new Date(typeof when === "number" ? when * 1000 : when);
  return isNaN(+d) ? String(when) : `${day(when)}, ${d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}`;
}

/** "a director", "an explanation" */
export const an = (noun: string): string => `${/^[aeiou]/i.test(noun) ? "an" : "a"} ${noun}`;

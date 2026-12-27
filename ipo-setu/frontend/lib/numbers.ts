// Numbers as people in India write them, and money in the unit their accounts are kept in.

const ZEROS = [0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66, 0x660, 0x6f0];
const latin = (s: string) => s.replace(/\p{Nd}/gu, (c) => {
  const n = c.codePointAt(0)!, z = ZEROS.find((x) => n >= x && n < x + 10);
  return z ? String(n - z) : c;
});

/** 1,00,72,581 or ₹ 10,064.84 or (120.50) for a loss, in the digits of any Indian language. Empty is null, anything
 *  else that is no number undefined. */
export function numberFrom(text: string): number | null | undefined {
  const t = latin(text).replace(/₹|Rs\.?|INR|\s|\u00a0|\u202f/gi, "").replace(/[−–]/g, "-").replace(/\/-$/, "");
  if (!t) return null;
  const minus = /^\((.*)\)$/.exec(t), core = (minus ? minus[1] : t).replace(/%$/, "");
  if (!/^-?(\d+|\d{1,3}(,\d{2,3})+)?(\.\d+)?$/.test(core) || !/\d/.test(core)) return undefined;
  const n = Number(core.replace(/,/g, "")) * (minus ? -1 : 1);
  return Number.isFinite(n) ? n : undefined;
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const monthNo = (t: string) => (/^\d+$/.test(t) ? Number(t) : t.length < 3 ? 0 : MONTHS.findIndex((m) => m.toLowerCase().startsWith(t.toLowerCase())) + 1);
const fullYear = (t: string) => (t.length === 4 ? Number(t) : t.length === 2 ? (Number(t) > 60 ? 1900 : 2000) + Number(t) : 0);

/** A date as it stands in Indian papers and spreadsheets, the day before the month: 31/03/2025, 31-Mar-25, March 31, 2025.
 *  The answer is written 2025-03-31. Nothing for what is no date. */
export function dateFrom(text: string): string | undefined {
  const t = latin(text).trim().replace(/(\d)(st|nd|rd|th)\b/i, "$1");
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(t), day = /^(\d{1,2})[\s./-]+([a-z]+|\d{1,2})[\s.,/-]+(\d{4}|\d{2})$/i.exec(t), us = /^([a-z]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})$/i.exec(t);
  const [y, m, d] = iso ? [Number(iso[1]), Number(iso[2]), Number(iso[3])] : day ? [fullYear(day[3]), monthNo(day[2]), Number(day[1])] : us ? [Number(us[3]), monthNo(us[1]), Number(us[2])] : [0, 0, 0];
  const at = new Date(Date.UTC(y, m - 1, d));
  return y >= 1800 && y < 2200 && m >= 1 && at.getUTCMonth() === m - 1 && at.getUTCDate() === d ? at.toISOString().slice(0, 10) : undefined;
}

/** A month, however it is written: Apr-24, 04/2024, April 2024. The answer is written April 2024. */
export function monthFrom(text: string): string | undefined {
  const m = /^([a-z]+|\d{1,2})[\s.,/'’-]*(\d{4}|\d{2})$/i.exec(latin(text).trim()), n = m ? monthNo(m[1]) : 0;
  return m && n >= 1 && n <= 12 ? `${MONTHS[n - 1]} ${fullYear(m[2])}` : undefined;
}
/** The months of a year of the accounts, in their order. The year begins on April 1, so a part of it does too. */
export function monthsUntil(endDate: any): string[] {
  const at = /^(\d{4})-(\d{2})-\d{2}$/.exec(endDate ?? "");
  if (!at) return [];
  const y = Number(at[1]), m = Number(at[2]), first = m >= 4 ? y : y - 1;
  return Array.from({ length: (m + 8) % 12 + 1 }, (_, i) => `${MONTHS[(3 + i) % 12]} ${3 + i > 11 ? first + 1 : first}`);
}
/** What a spreadsheet puts on the clipboard: rows, and cells with a tab between them. A cell that has several lines
 *  stands in quotation marks. */
export function cellsFrom(text: string): string[][] {
  const rows: string[][] = [[""]], t = text.replace(/\r\n?/g, "\n").replace(/\n$/, "");
  let quoted = false;
  for (let i = 0; i < t.length; i++) {
    const row = rows[rows.length - 1], at = row.length - 1, c = t[i];
    if (quoted && c === '"' && t[i + 1] === '"') { row[at] += c; i++; }
    else if (quoted) { if (c === '"') quoted = false; else row[at] += c; }
    else if (c === '"' && !row[at]) quoted = true;
    else if (c === "\t") row.push("");
    else if (c === "\n") rows.push([""]);
    else row[at] += c;
  }
  return rows;
}

/** Its place in time, to put months in order. */
export const monthPlace = (month: any): number => {
  const m = typeof month === "string" ? monthFrom(month)?.split(" ") : undefined;
  return m ? Number(m[1]) * 12 + MONTHS.indexOf(m[0]) : NaN;
};

export const inIndian = (n: number, digits = 6): string => n.toLocaleString("en-IN", { maximumFractionDigits: digits });

/* The data keeps money in ₹ million, because the documents print it so. Accounts are kept in lakh or crore. */
export type MoneyUnit = "lakh" | "crore" | "million";
export const MONEY_UNITS: MoneyUnit[] = ["lakh", "crore", "million"];
const PER_MILLION: Record<MoneyUnit, number> = { lakh: 10, crore: 0.1, million: 1 };
/** Without the dust of floating point: 870.26 lakh is 87.026 million, not 87.02600000000001. */
const clean = (n: number) => Number(n.toPrecision(14));
export const fromMillion = (n: number, unit: MoneyUnit): number => clean(n * PER_MILLION[unit]);
export const toMillion = (n: number, unit: MoneyUnit): number => clean(unit === "crore" ? n * 10 : n / PER_MILLION[unit]);

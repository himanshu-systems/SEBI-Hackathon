// The papers behind the statements of the offer document: which of them the company has, and since when.
import { changeIssuer } from "./draft";
import { onArrival } from "./library";
import type { EvidenceKind, EvidenceRecord, EvidenceStatus } from "./api";

/** Papers are kept by kind, and their names in the program's list begin with it: cert.waca, doc.moa-aoa. */
const LISTS: Record<string, string> = { cert: "certificates", consent: "consents", agr: "agreements", doc: "documents" };
const listOf = (id: string): string | undefined => (id.includes(".") ? LISTS[id.split(".")[0]] : undefined);
export const isPaper = (id: string): boolean => !!listOf(id);

export const PAPER_KINDS: { kind: EvidenceKind; label: string }[] = [
  { kind: "document", label: "Reports, resolutions and other papers" }, { kind: "certificate", label: "Certificates" },
  { kind: "consent", label: "Consents" }, { kind: "agreement", label: "Agreements" },
];
export const PAPER_STATUS: { status: EvidenceStatus; label: string; tone: "needs" | "amber" | "green" | "neutral" }[] = [
  { status: "not_started", label: "Not asked for yet", tone: "needs" }, { status: "requested", label: "Requested", tone: "amber" },
  { status: "received", label: "Received", tone: "green" }, { status: "not_applicable", label: "Does not apply", tone: "neutral" },
];

export const paperOf = (issuer: any, id: string): EvidenceRecord | undefined =>
  issuer?.evidence?.[listOf(id) ?? ""]?.find((r: any) => r?.id === id);

/** The data with something new about one paper. An emptied value is taken out. */
export function withPaper(issuer: any, id: string, news: EvidenceRecord): any {
  const list = listOf(id);
  if (!list) return issuer;
  const rows: any[] = issuer.evidence?.[list] ?? [], i = rows.findIndex((r) => r?.id === id);
  const next = Object.fromEntries(Object.entries({ id, ...rows[i], ...news }).filter(([, v]) => v !== undefined && v !== null && v !== ""));
  return { ...issuer, evidence: { ...issuer.evidence, [list]: i < 0 ? [...rows, next] : rows.map((r, n) => (n === i ? next : r)) } };
}
export const changePaper = (id: string, news: EvidenceRecord) => changeIssuer((d) => withPaper(d, id, news));

// A file somebody uploaded as this very paper: it has been received, whichever page is open when it arrives.
onArrival((doc) => {
  if (isPaper(doc.category)) changeIssuer((d) => withPaper(d, doc.category, { status: "received", reference: paperOf(d, doc.category)?.reference || doc.name }));
});

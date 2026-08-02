/* ============================================================================
   Field paths, said in English.
   ----------------------------------------------------------------------------
   Provenance is stored as the path into the issuer document —
   `financials.periods[FY2026].revenueFromOperationsMn`. That is exactly right for
   an audit trail and exactly wrong to show a founder, who reads it as a bug.

   These turn a path into the sentence a person would say. Nothing is invented: if
   a segment is not recognised it is de-camel-cased rather than guessed at, so an
   unknown field degrades to "Revenue from operations Mn" and never to silence.

   The raw path is still available — callers show it as secondary text — because a
   merchant banker checking the trail does want the exact field.
   ========================================================================== */

/** Sections of the issuer document, as their owners refer to them. */
const SECTION: Record<string, string> = {
  identity: "Company details",
  offer: "The issue",
  intermediaries: "Appointed intermediaries",
  business: "Your business",
  financials: "Restated financials",
  capitalStructure: "Capital structure",
  people: "Directors and promoters",
  objects: "Objects of the issue",
  evidence: "Supporting documents",
  legal: "Litigation and approvals",
  industry: "Industry report",
  assets: "Images",
  meta: "Record keeping",
};

/** Leaf fields whose plain name is not simply the de-camel-cased key. */
const FIELD: Record<string, string> = {
  revenueFromOperationsMn: "Revenue from operations",
  otherIncomeMn: "Other income",
  patMn: "Profit after tax",
  ebitdaMn: "EBITDA",
  netWorthMn: "Net worth",
  equityShareCapitalMn: "Equity share capital",
  totalBorrowingsMn: "Total borrowings",
  totalAssetsMn: "Total assets",
  reservesMn: "Reserves and surplus",
  amountMn: "Amount",
  faceValue: "Face value per share",
  freshIssueMn: "Fresh issue size",
  statesCount: "Number of states you operate in",
  utCount: "Number of union territories you operate in",
  legalName: "Registered company name",
  cin: "Corporate Identity Number",
  incorporationDate: "Date of incorporation",
  endDate: "Period end date",
  verticals: "Business verticals",
  strengths: "Competitive strengths",
  strategies: "Business strategies",
  facilities: "Plants and premises",
  employees: "Employee numbers",
  directors: "Board of directors",
  promoters: "Promoters",
  leadManagers: "Lead Manager",
  registrar: "Registrar to the Issue",
  customerConcentration: "Customer concentration",
  supplierConcentration: "Supplier concentration",
};

/** camelCase / snake_case → "Sentence case words", with unit suffixes dropped.
 *  Sentence case, not Title Case: "Pre issue shares outstanding", not
 *  "Pre Issue Shares Outstanding". Acronyms keep their capitals. */
function words(key: string): string {
  const parts = key
    .replace(/Mn$/, "")            // the model stores ₹ million; the reader does not care
    .replace(/Pct$/, " percent")
    .replace(/_/g, " ")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/\s+/g, " ")
    .trim()
    .split(" ")
    .map((w) => (/^[A-Z0-9]{2,}$/.test(w) ? w : w.toLowerCase()));
  if (!parts.length) return "";
  const first = parts[0];
  parts[0] = /^[A-Z0-9]{2,}$/.test(first) ? first : first.charAt(0).toUpperCase() + first.slice(1);
  return parts.join(" ");
}

/**
 * A field path as a sentence.
 *
 * `financials.periods[FY2026].revenueFromOperationsMn`
 *   → "Revenue from operations · FY2026 · from your restated financials"
 */
export function humanisePath(path: string): string {
  if (!path) return "";

  // The narrative engine marks values it worked out rather than read.
  const calc = path.match(/^(computed|derived):\s*(.+)$/i);
  if (calc) {
    // Expand known field tokens, de-camel unknown ones, and leave acronyms alone:
    // EBITDA and PAT must not become "eBITDA" and "pAT".
    let rest = calc[2].replace(/[A-Za-z][A-Za-z0-9]*/g, (tok) => {
      if (FIELD[tok]) return FIELD[tok].toLowerCase();
      if (/^[A-Z0-9]+$/.test(tok)) return tok;        // acronym — leave it
      if (/[a-z][A-Z]/.test(tok)) return words(tok).toLowerCase();
      return tok;
    });
    rest = rest.replace(/\bCAGR\b/, "compound annual growth").replace(/\s{2,}/g, " ").trim();
    return `Worked out from your figures — ${rest}`;
  }

  // Pull out any [FY2026] / [0] index and keep it as context.
  const periods: string[] = [];
  const clean = path.replace(/\[([^\]]+)\]/g, (_, k) => {
    if (!/^\d+$/.test(k)) periods.push(k);
    return "";
  });

  const parts = clean.split(".").filter(Boolean);
  if (!parts.length) return path;

  const section = SECTION[parts[0]];
  const leaf = parts[parts.length - 1];
  const name = FIELD[leaf] ?? words(leaf);

  const bits = [name];
  if (periods.length) bits.push(periods.join(", "));
  if (section && parts.length > 1) bits.push(`from ${section.toLowerCase()}`);
  return bits.join(" · ");
}

/** Short form for a chip: just the field name and period, no provenance clause. */
export function humaniseShort(path: string): string {
  const full = humanisePath(path);
  return full.split(" · from ")[0];
}

/** Title text for a figure the audit could not trace to any field. */
export const UNSOURCED_HINT =
  "This figure is not in your data — check it against the source document before filing.";

// The draft as a file: to take it to another computer, to send it to the lead manager, or to keep it as it is today.
// The draft itself is kept in one browser only.
import { api, download } from "./api";
import { DRAFT_KEY, Draft, draftOf, startDraft } from "./draft";
import { restoreKV } from "./storage";

/** The company's name as part of a file name. */
export const fileName = (issuer: any): string => {
  const name = issuer?.identity?.legalName;
  return (typeof name === "string" ? name : "").replace(/[^\p{L}\p{M}\p{N}&().-]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 120) || "Draft";
};

/** Hands out exactly what the browser holds, even when the pages cannot show it. */
export async function saveCopy(): Promise<string> {
  const text = (await restoreKV(DRAFT_KEY)) ?? "{}", d = new Date(), two = (n: number) => String(n).padStart(2, "0");
  const file = `${fileName(draftOf(text).issuer)}-${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}.ipo.json`;
  download(new Blob([text], { type: "application/json" }), file);
  return file;
}

const LARGEST = 60 * 1024 * 1024;                     // what the server accepts of one company's data
const NOT_ONE = "This is not a saved draft. “Save a copy” makes a file that ends in .ipo.json.";

/** A saved draft, or the data of one company alone. */
export function draftIn(text: string): Draft & { issuer: any } {
  let got: any;
  try { got = JSON.parse(text); } catch { throw new Error(NOT_ONE); }
  const draft = draftOf(JSON.stringify(got?.issuer ? got : { issuer: got }));
  if (!draft.issuer || Array.isArray(draft.issuer) || typeof draft.issuer.offer !== "object") throw new Error(NOT_ONE);
  return { ...draft, issuer: draft.issuer };
}

/** Opens a saved draft in place of the present one. The server looks at it first: a file that somebody changed by hand must not
 *  end as a draft that no page can show. */
export async function openCopy(file: File): Promise<void> {
  if (file.size > LARGEST) throw new Error("This file is too large to be a saved draft.");
  const { issuer, ...rest } = draftIn(await file.text());
  await api.validate(issuer);
  startDraft(issuer, rest);
}

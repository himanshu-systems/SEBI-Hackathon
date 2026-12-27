import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { CHOICES, FIELDS, OWN_SCREEN, SECTIONS, SHAPES } from "@/lib/fields";
import { below, choicesOf, isSingle, kindOf, Place, placeOf, wordsOf } from "@/lib/model";

/* The form is built from the server's data model. These tests fail as soon as the model gets a field that the form has
   no words for, or no way to fill in. */

const schema = JSON.parse(readFileSync(join(__dirname, "../../../backend/schemas/issuer-data-model.schema.json"), "utf8"));

/** Every place of the model that the form shows, each shape once. */
function everyPlace(): Map<string, Place> {
  const all = new Map<string, Place>(), shapes = new Set<string>();
  const walk = (at: Place) => {
    if (at.base !== at.key) { if (shapes.has(at.base)) return; shapes.add(at.base); }
    const add = (step: string | number) => { const next = below(schema, at, step); if (next) { all.set(next.key, next); walk(next); } };
    Object.keys(at.node.properties ?? {}).forEach(add);
    if (at.node.items) add(0);
    if (at.node.additionalProperties && typeof at.node.additionalProperties === "object") add("any");
  };
  for (const section of SECTIONS) { const at = placeOf(schema, section)!; all.set(section, at); walk(at); }
  return all;
}
const places = everyPlace();
const isEntry = (key: string) => key.endsWith("[]") || key.endsWith(".*");
/** The statements of the accounts are filled from the uploaded files, with their own table. */
const fromFiles = (key: string) => /^(financialSchedule|scheduleRow)/.test(key);

test("every part of the data model has a place in the form", () => {
  expect([...SECTIONS, ...OWN_SCREEN].sort()).toEqual(Object.keys(schema.properties).sort());
  expect(places.size).toBeGreaterThan(400);
});
test("every field has words, and no words are left over", () => {
  const need = [...places.keys()].filter((k) => !isEntry(k) && !fromFiles(k));
  expect(need.filter((k) => !FIELDS[k]), "fields without words").toEqual([]);
  expect(Object.keys(FIELDS).filter((k) => !places.has(k)), "words without a field").toEqual([]);
});
test("no two fields side by side have the same name", () => {
  for (const [key, at] of places) {
    const labels = Object.keys(at.node.properties ?? {}).map((p) => wordsOf(below(schema, at, p)!.key).label);
    expect(new Set(labels).size, `${key || "the whole record"}: ${labels.join(", ")}`).toBe(labels.length);
  }
});
test("every fixed choice has words", () => {
  const missing: string[] = [];
  for (const [key, at] of places) if (["choice", "choices"].includes(kindOf(at)) && !isEntry(key) && !wordsOf(key).years)
    for (const { value } of choicesOf(at)) if (!FIELDS[key]?.choices?.[value] && !CHOICES[value]) missing.push(`${key}: ${value}`);
  expect(missing).toEqual([]);
});
test("shapes used in several places are the ones the model names", () => {
  const found: Record<string, string> = {};
  const walk = (node: any, path: string) => {
    const real = (node?.oneOf ?? node?.anyOf)?.find((n: any) => n.type !== "null") ?? node;
    if (real?.$ref) { found[path] = real.$ref.split("/").pop(); return; }
    for (const [k, v] of Object.entries(real?.properties ?? {})) walk(v, path ? `${path}.${k}` : k);
    if (real?.items) walk(real.items, `${path}[]`);
  };
  for (const section of SECTIONS) walk(schema.properties[section], section);
  expect(Object.fromEntries(Object.entries(found).filter(([, shape]) => !fromFiles(shape)))).toEqual(SHAPES);
});
test("a list shown as a table has only fields that fit into one box", () => {
  const tables = [...places].filter(([key]) => FIELDS[key]?.table);
  expect(tables.length).toBeGreaterThan(5);
  for (const [key, at] of tables) {
    const entry = below(schema, at, 0)!;
    for (const p of Object.keys(entry.node.properties)) expect(isSingle(kindOf(below(schema, entry, p)!)), `${key}[].${p}`).toBe(true);
  }
});
test("“there is none” can be said exactly where the documents print it", () => {
  const said = Object.keys(FIELDS).filter((k) => FIELDS[k].none).sort();
  expect(said).toEqual([
    // an empty list is an answer
    "business.sectors", "capitalStructure.pledgedShares", "financials.contingentLiabilities", "financials.relatedParty.transactions", "identity.formerNames", "industry.peerCompanies", "legal.keyRegulations", "legal.litigation",
    "offer.components.offerForSale", "people.directors[].otherDirectorships", "people.groupCompanies", "people.subsidiaries",
    // and so is an empty value
    "financials.specialTaxBenefits", "legal.governmentApprovals[].validUntil", "legal.materialDevelopments", "objects.appraisedBy", "objects.bridgeFinancing",
  ].sort());
  for (const key of said) {
    const { node } = places.get(key)!, empty = node.type === "array" || [node.type].flat().includes("null") || node.oneOf || node.anyOf;
    expect(empty, `${key} must be able to hold it`).toBeTruthy();
  }
});
test("no limit of the law stands in the words of a field", () => {
  // Limits change. They are shown by the checks and on the page about the law, which are kept up to date.
  const figures = Object.entries(FIELDS).filter(([, f]) => /₹\s?\d|\d\s?%|\b\d+ (crore|lakh|years|months|allottees)\b/i.test(f.hint ?? "")).map(([k, f]) => `${k}: ${f.hint}`);
  expect(figures).toEqual([]);
});

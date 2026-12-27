import { expect, test } from "@playwright/test";
import { calledAt, entryName, humanisePath } from "@/lib/humanise";
import { isEmpty, kept, originOf, putBack, steps, valueAt, withEntry, withoutEntry, withValue, written, yearName } from "@/lib/paths";

const file = (page: number) => ({ source: "upload" as const, document: "Accounts.pdf", documentRef: "d1", page });
const company = () => ({
  people: { directors: [{ name: "Asha" }, { name: "Binod" }, { name: "Chitra" }] },
  financials: { periods: [{ periodId: "FY2025", patMn: 5 }] },
  meta: { fieldProvenance: { "people.directors[0].name": file(1), "people.directors[2].name": file(3), "financials.periods[FY2025].patMn": file(9) } },
});

test("a place is read as it was written", () => {
  for (const path of ["identity.cin", "people.directors[0].name", "financials.periods[FY2025].patMn", "financials.mdnaNotes[Cost of materials consumed]", "offer.components.freshIssue.amountMn"]) expect(written(steps(path))).toBe(path);
  expect(valueAt(company(), "financials.periods[FY2025].patMn")).toBe(5);
  expect(valueAt(company(), "people.kmp[4].name")).toBeUndefined();
});

test("what a person types is theirs, and nothing else changes", () => {
  const before = company(), after = withValue(before, "people.directors[0].name", "Asha Rao");
  expect(valueAt(after, "people.directors[0].name")).toBe("Asha Rao");
  expect(originOf(after, "people.directors[0].name")?.source).toBe("wizard");
  expect(originOf(after, "people.directors[2].name")?.page).toBe(3);
  expect(after.financials).toBe(before.financials);
  expect(before.people.directors[0].name).toBe("Asha");
});

test("a value taken back is gone, and no note is left on it", () => {
  const after = withValue(company(), "financials.periods[FY2025].patMn", undefined);
  expect(valueAt(after, "financials.periods[FY2025]")).toEqual({ periodId: "FY2025" });
  expect(originOf(after, "financials.periods[FY2025].patMn")).toBeUndefined();
});

test("a year that has gone is not made again by a late answer", () => {
  const before = company();
  expect(withValue(before, "financials.periods[FY2031].patMn", 7)).toBe(before);
});

test("an entry goes and comes back with its sources", () => {
  const before = company(), { data, removed } = withoutEntry(before, "people.directors", 0);
  expect(data.people.directors.map((d: any) => d.name)).toEqual(["Binod", "Chitra"]);
  expect(originOf(data, "people.directors[1].name")?.page).toBe(3);
  const back = withEntry(data, removed);
  expect(back.people).toEqual(before.people);
  expect(originOf(back, "people.directors[0].name")?.page).toBe(1);
  expect(originOf(back, "people.directors[2].name")?.page).toBe(3);
});

test("with the last entry the list goes too, because an empty list says that there are none", () => {
  let d: any = company();
  for (let i = 0; i < 3; i++) d = withoutEntry(d, "people.directors", 0).data;
  expect(d.people.directors).toBeUndefined();
});

test("many entries are taken back together", () => {
  const before = company(), now = kept(before, "people.directors");
  expect(putBack(withValue(before, "people.directors", [{ name: "Somebody else" }]), now)).toEqual(before);
  const none = { people: {}, meta: { fieldProvenance: {} } };
  expect(putBack(withValue(none, "people.kmp", [{ name: "A" }]), kept(none, "people.kmp")).people).toEqual({});
});

test("nothing said, against an answer", () => {
  for (const v of [undefined, null, "", {}, { a: "", b: { c: null } }]) expect(isEmpty(v), JSON.stringify(v)).toBe(true);
  for (const v of [0, false, [], "x", { a: 0 }]) expect(isEmpty(v), JSON.stringify(v)).toBe(false);
});

test("names people know", () => {
  expect(yearName("FY2025")).toBe("Fiscal 2025");
  expect(yearName("STUB2025", { financials: { periods: [{ periodId: "STUB2025", kind: "stub", endDate: "2025-12-31" }] } })).toBe("9 months to 31 Dec 2025");
  expect(entryName("legal.governmentApprovals", { approval: "PAN", category: "tax" }, 0)).toBe("PAN");
  expect(entryName("legal.governmentApprovals", { category: "tax" }, 1)).toBe("Licence or approval 2");
  expect(entryName("legal.litigation", { category: "tax", entityClass: "company", direction: "against" }, 0)).toBe("Tax cases against the company");
  expect(humanisePath("people.directors[1].dateOfBirth", company())).toContain("Binod");
  expect(calledAt("financials.periods[FY2025].patMn", company()).of).toEqual(["Fiscal 2025"]);
});

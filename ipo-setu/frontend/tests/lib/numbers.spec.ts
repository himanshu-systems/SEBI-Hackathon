import { expect, test } from "@playwright/test";
import { cellsFrom, dateFrom, fromMillion, inIndian, monthFrom, monthPlace, monthsUntil, numberFrom, toMillion } from "@/lib/numbers";

const each = <T,>(what: string, read: (text: string) => T, cases: [string, T][]) =>
  test(what, () => { for (const [text, want] of cases) expect<unknown>(read(text), `“${text}”`).toEqual(want); });

each("numbers as they stand in Indian papers", numberFrom, [
  ["1,00,72,581", 10072581], ["₹ 10,064.84", 10064.84], ["Rs. 5,00,000/-", 500000], ["(120.50)", -120.5], ["−12", -12], ["12.5%", 12.5], ["१,२५,०००", 125000], ["૧૨", 12], ["1000", 1000],
  ["", null], ["  ", null], ["Nil", undefined], ["12.5.6", undefined], ["1,2,3", undefined], ["12 lakh", undefined], ["-", undefined], ["₹", null],
]);
each("dates, the day before the month", dateFrom, [
  ["31/03/2025", "2025-03-31"], ["31-03-25", "2025-03-31"], ["31.3.2025", "2025-03-31"], ["31-Mar-25", "2025-03-31"], ["31 March 2025", "2025-03-31"], ["March 31, 2025", "2025-03-31"],
  ["Sept 5, 2024", "2024-09-05"], ["1st April 2024", "2024-04-01"], ["2025-03-31 00:00:00", "2025-03-31"], ["०१/०४/२०२४", "2024-04-01"], ["15-Aug-1947", "1947-08-15"],
  ["31/02/2025", undefined], ["13/13/2025", undefined], ["March 2025", undefined], ["12", undefined], ["45382", undefined], ["", undefined],
]);
each("months", monthFrom, [
  ["Apr-24", "April 2024"], ["April 2024", "April 2024"], ["04/2024", "April 2024"], ["Apr'24", "April 2024"], ["Sept 2023", "September 2023"],
  ["13/2024", undefined], ["April", undefined], ["2024", undefined], ["Ma 2024", undefined],
]);

test("the months of a year of the accounts", () => {
  const year = monthsUntil("2025-03-31");
  expect([year.length, year[0], year[8], year[9], year[11]]).toEqual([12, "April 2024", "December 2024", "January 2025", "March 2025"]);
  expect(monthsUntil("2025-12-31")).toHaveLength(9);
  expect(monthsUntil("2025-04-30")).toEqual(["April 2025"]);
  expect(monthsUntil(undefined)).toEqual([]);
  for (let i = 1; i < year.length; i++) expect(monthPlace(year[i])).toBe(monthPlace(year[i - 1]) + 1);
  expect(monthPlace("soon")).toBeNaN();
});

test("what a spreadsheet copies", () => {
  expect(cellsFrom("a\tb\r\nc\t\r\n")).toEqual([["a", "b"], ["c", ""]]);
  expect(cellsFrom('"two\nlines"\tc\n')).toEqual([["two\nlines", "c"]]);
  expect(cellsFrom('"say ""x"""\t5" pipe')).toEqual([['say "x"', '5" pipe']]);
  expect(cellsFrom("x")).toEqual([["x"]]);
});

test("money goes into another unit and back unchanged", () => {
  for (const unit of ["lakh", "crore", "million"] as const)
    for (const typed of [870.26, 0.01, 52, 12345678.9, 0, -3.3]) expect(fromMillion(toMillion(typed, unit), unit), `${typed} ${unit}`).toBe(typed);
  expect(toMillion(5200, "lakh")).toBe(520);
  expect(toMillion(52, "crore")).toBe(520);
  expect(inIndian(10072581)).toBe("1,00,72,581");
});

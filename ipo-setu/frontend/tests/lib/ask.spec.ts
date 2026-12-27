import { expect, test } from "@playwright/test";
import { Answer, asText, askedIn, askLink, nameOf } from "../../lib/ask";
import { excerpt } from "../../lib/clauses";
import { draftIn, fileName } from "../../lib/copy";

const shown = (text: string, ...spans: [number, number][]) => { const { parts, whole } = excerpt(text, spans); return { parts: parts.map((p) => p.text), marks: parts.flatMap((p) => p.spans.map(([a, b]) => [...p.text].slice(a, b).join(""))), whole }; };
const at = (text: string, words: string): [number, number] => { const a = [...text.slice(0, text.indexOf(words))].length; return [a, a + [...words].length]; };

test("a question travels in the address, behind the # and whole", () => {
  for (const [question, where] of [["How much must the promoters keep?", "all"], ["50% & more? #1 a+b", "law"], ["क्या आईपीओ के पैसे से कर्ज चुकाया जा सकता है?", "documents"]] as const) {
    const link = askLink(question, where);
    expect(link).toMatch(/^\/ask#/);
    expect(askedIn(link.slice(link.indexOf("#")))).toEqual({ question, where });
  }
  expect(askedIn("")).toEqual({ question: "", where: "all" });
  expect(askedIn("#q=x&in=nowhere")).toEqual({ question: "x", where: "all" });
  expect(askedIn(`#q=${"x".repeat(900)}`).question.length).toBeLessThanOrEqual(600);
  expect(askedIn("#q=%E0%A4%A")).toMatchObject({ where: "all" });                       // a link that was cut in the middle
});

test("of a passage, the lines that answer are shown first", () => {
  const text = "The first line speaks of something else.\nThe registrar is Maashitla.\nThe last line does, too.";
  const got = shown(text, at(text, "The registrar is Maashitla."));
  expect(got.parts.join("\n")).toBe("The registrar is Maashitla.");
  expect(got.whole).toBe(false);
  expect(got.marks).toEqual([]);                                                          // all that is shown is the answer: nothing to mark
  expect(shown("One line only.", [0, 14])).toEqual({ parts: ["One line only."], marks: [], whole: true });
});

test("the words that prove a sentence are marked, and what was shown stays", () => {
  const text = "The first line speaks of something else.\nThe registrar is Maashitla.\nIts office is in Delhi.", all: [number, number][] = [at(text, "The registrar is Maashitla.")];
  const { parts } = excerpt(text, all, [at(text, "is Maashitla")]);
  expect(parts.map((p) => p.text)).toEqual(["The registrar is Maashitla."]);
  expect(parts[0].spans.map(([a, b]) => parts[0].text.slice(a, b))).toEqual(["is Maashitla"]);
  const other = excerpt(text, all, [at(text, "Its office is in Delhi.")]);                  // proved by a line that was not shown yet
  expect(other.parts.map((p) => p.text)).toEqual(["The registrar is Maashitla.\nIts office is in Delhi."]);
  expect(other.parts[0].spans).toEqual([[28, 51]]);
});

test("a row of figures is shown in its table, under its heads", () => {
  const text = "-----------\nParticulars | Fiscal 2025 | Fiscal 2024\nRevenue | 10,068.00 | 6,065.10\nProfit | 1,057.10 | 218.30\nThe figures are restated.";
  const got = shown(text, at(text, "Revenue | 10,068.00 | 6,065.10"));
  expect(got.parts.join("\n")).toBe("Particulars | Fiscal 2025 | Fiscal 2024\nRevenue | 10,068.00 | 6,065.10\nProfit | 1,057.10 | 218.30");
  expect(got.marks.join("")).toContain("10,068.00");
  expect(got.marks.join("")).not.toContain("1,057.10");
});

test("a long table shows its first rows and those around the answer", () => {
  const rows = Array.from({ length: 60 }, (_, i) => `Row ${i} | ${i * 10}`), text = ["Name | Value", ...rows].join("\n");
  const got = shown(text, at(text, "Row 40 | 400")), all = got.parts.join("\n");
  expect(all).toContain("Name | Value");
  expect(all).toContain("Row 40 | 400");
  expect(all.split("\n").length).toBeLessThan(16);
});

test("the marks are where the server put them, whatever stands before them", () => {
  const text = "शेयर 😀 first line\nsecond line is the answer and goes on\nthird";       // 😀 counts once for the server and twice in JavaScript
  expect(shown(text, at(text, "is the answer")).marks).toEqual(["is the answer"]);
});

const answer = (over: Partial<Answer>): Answer => ({
  question: "How much?", language: "en", understoodAs: "", status: "answered", why: "", note: "", leads: "law", sources: [], answers: [], numbers: [], coming: [],
  transition: null, checks: [], written: null, writtenProblem: "", engine: { provider: "none", model: "", live: false }, confidence: 1, ms: 1, ...over,
} as Answer);
const law = { n: 1, kind: "law", id: "a", source: "icdr-2018", title: "SEBI (ICDR) Regulations, 2018", short: "ICDR", ref: "Reg 236(1)", heading: "Promoters", status: "in_force", page: 178, text: "(1) At least twenty per cent.", quote: [[4, 29]], asOf: "2026-03-21", url: "https://example.org/a.pdf#page=178" } as any;

test("a copied answer says where every word is from, and what is not law", () => {
  const got = asText(answer({
    sources: [law, { ...law, n: 2, id: "b", kind: "document", title: "Accounts.pdf", ref: "page 1", status: "document", page: 1, text: "Revenue | 10", quote: [], url: undefined }],
    answers: [{ path: "x", section: "", of: "Fiscal 2025", label: "revenue", value: 1, shown: "₹1 crore", score: 1 } as any],
    written: { sentences: [{ text: "They keep 20%.", source: 1, quote: "At least twenty per cent.", at: [] }], missing: "", dropped: [], engine: { provider: "x", model: "y", live: true }, language: "en", sources: [] } as any,
  }));
  for (const words of ["How much?", "They keep 20%. [1]", "Written by AI", "Revenue, Fiscal 2025: ₹1 crore (from the draft)", "[1] ICDR, Regulation 236(1). SEBI (ICDR) Regulations, 2018, as of 21 Mar 2026 (In force)", "“At least twenty per cent.”", "https://example.org/a.pdf#page=178", "[2] Accounts.pdf, page 1 (Your file)"]) expect(got).toContain(words);
  expect(nameOf({ ...law, ref: "", short: "SEBI Board, 22 Dec 2026", page: 3 })).toBe("SEBI Board, 22 Dec 2026, page 3");
});

test("a saved draft is known from any other file", () => {
  const issuer = { identity: { legalName: "A & B Foods (India) Limited" }, offer: { platform: "BSE_SME" } };
  expect(draftIn(JSON.stringify({ issuer, step: 3, done: [0, 1], writing: {} }))).toEqual({ issuer, step: 3, done: [0, 1], writing: {} });
  expect(draftIn(JSON.stringify(issuer))).toEqual({ issuer });                             // the data alone
  for (const wrong of ["", "not json", "[]", "null", "3", "{}", '{"issuer": 3}', '{"issuer": []}', '{"issuer": {"offer": "x"}}', '{"name": "package.json", "version": "1"}'])
    expect(() => draftIn(wrong), wrong).toThrow(/not a saved draft/);
  expect(fileName(issuer)).toBe("A-&-B-Foods-(India)-Limited");
  expect(fileName({ identity: { legalName: "शक्ति उद्योग लिमिटेड" } })).toBe("शक्ति-उद्योग-लिमिटेड");
  for (const x of [undefined, {}, { identity: { legalName: "" } }, { identity: { legalName: "///" } }, { identity: { legalName: { x: 1 } } }]) expect(fileName(x)).toBe("Draft");
  expect(fileName({ identity: { legalName: "../../etc/passwd" } })).not.toContain("/");
});

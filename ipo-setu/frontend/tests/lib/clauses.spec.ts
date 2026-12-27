import { expect, test } from "@playwright/test";
import { askedFor, calm, depths, earlier, fullName, headingOf, lines, omittedText, whereIn } from "../../lib/clauses";
import { chapters, entryOf, narrowed, quantity } from "../../lib/law";
import { cellsOf, isRow } from "../../lib/rows";

const deep = (labels: string) => { const d = depths(); return labels.split(" ").map((l) => d(l)).join(""); };

test("a clause stands as deep as the row it belongs to", () => {
  expect(deep("1 a b c 2 a b 3")).toBe("01110110");
  expect(deep("1 a i ii iii b 2")).toBe("0122210");
  expect(deep("a b c d e f g h i j")).toBe("0000000000");          // here (i) comes after (h)
  expect(deep("1 h i j")).toBe("0111");
  expect(deep("a i ii iii iv v vi b")).toBe("01111110");
  expect(deep("10 A 1 a b 2 B 1")).toBe("01233212");               // the numbers begin again inside (A)
  expect(deep("1 1A 2 2A 2B 3")).toBe("000000");
  expect(deep("I a b II a")).toBe("01101");
  expect(deep("3 e f")).toBe("011");                               // the page begins in the middle
  expect(deep("1 a d")).toBe("011");                               // (b) and (c) were omitted
  expect(deep("y z aa ab")).toMatch(/^000/);
});

test("lines keep every word, their labels and the marks of the quotation", () => {
  const text = "(1) An issuer shall ensure that:\n(a) it has made an application;\n(b) all shares are fully paid.\nProvided that this is so.\nExplanation: For this:\n(I) “price” means the price.";
  const start = text.indexOf("fully"), [got] = lines([{ text, spans: [[start, start + 10]] }]);
  expect(got.map((l) => `${l.depth}${l.label}`)).toEqual(["0(1)", "1(a)", "1(b)", "1", "0", "0(I)"]);
  expect(got[2].pieces).toEqual([{ text: "all shares are ", marked: false }, { text: "fully paid", marked: true }, { text: ".", marked: false }]);
  const words = (t: string) => t.replace(/\s+/g, " ").trim();
  expect(words(got.map((l) => `${l.label} ${l.pieces.map((p) => p.text).join("")}`).join(" "))).toBe(words(text));
});

test("after an explanation the clauses go on where they stopped", () => {
  const [got] = lines([{ text: "(1) An issuer shall ensure that:\n(e) it has made arrangements:\nExplanation: “project” means the object:\n(a) first;\n(b) second.\n(f) the offer for sale;\n(2) The amount" }]);
  expect(got.map((l) => `${l.depth}${l.label}`)).toEqual(["0(1)", "1(e)", "0", "0(a)", "0(b)", "1(f)", "0(2)"]);
});

test("the clause somebody asked for is found, with what belongs to it", () => {
  const all = lines([{ text: "(1) An issuer shall ensure that:\n(e) it has made arrangements:\nProvided that so.\n(f) the offer:\n(i) one;\n(ii) two.\n(g) the shares." }, { text: "(2) The amount\n(f) another." }]);
  const words = (ref: string) => [...askedFor(all, ref)].map((l) => l.pieces.map((p) => p.text).join(""));
  expect(words("Reg 230(1)(f)")).toEqual(["the offer:", "one;", "two."]);
  expect(words("Reg 230(1)(f)(ii)")).toEqual(["two."]);
  expect(words("Reg 230(1)(e)")).toEqual(["it has made arrangements:", "Provided that so."]);
  expect(words("Reg 230(2)(f)")).toEqual(["another."]);
  for (const whole of ["Reg 230", "Reg 230(1)(e)-(g)", "Reg 230(3)", "Schedule VI, Part A", "Page 16", "Reg 230(1)(z)"]) expect(words(whole), whole).toEqual([]);
});

test("what stands over a provision", () => {
  const nine = "Chapter IX: SME > Part I: ELIGIBILITY > General conditions";
  expect(headingOf([{ heading: nine }, { heading: nine }], "Reg 230(1)(g)")).toEqual({ path: ["Chapter IX: SME", "Part I: ELIGIBILITY"], name: "Regulation 230(1)(g)", title: "General conditions" });
  expect(headingOf([{ heading: "Schedule VI: DISCLOSURES" }, { heading: "Schedule VI: DISCLOSURES > Part A – Offer" }], "Schedule VI, Part A")).toEqual({ path: ["Schedule VI: DISCLOSURES"], name: "Schedule VI, Part A", title: "" });
  expect(headingOf([{ heading: "Chapter 5: Compensation > one" }, { heading: "Chapter 5: Compensation > two" }], "Page 16")).toEqual({ path: ["Chapter 5: Compensation"], name: "Page 16", title: "" });
  expect(headingOf([{ heading: "The steps in short > 1. Decide" }], "The steps in short > 1. Decide")).toEqual({ path: ["The steps in short"], name: "1. Decide", title: "" });
  expect(headingOf([{ heading: "How long" }], "How long")).toEqual({ path: [], name: "How long", title: "" });
  expect(headingOf([], "Reg 38")).toEqual({ path: [], name: "Regulation 38", title: "" });
});

test("quoted words are found again however the lines are broken", () => {
  const text = "😀 The size of\nthe offer (for sale) is 20%.";
  const [[from, to]] = whereIn(text, "size of the  offer (for sale)");
  expect([...text].slice(from, to).join("")).toBe("size of\nthe offer (for sale)");
  expect(whereIn(text, "fifty")).toEqual([]);
  expect(whereIn(text, "  ")).toEqual([]);
});

test("an omitted regulation is laid out again, clause by clause", () => {
  expect(omittedText("Security deposit 38. (1) The issuer shall, before the opening, deposit one per cent. (2) The amount in sub-regulation (1) shall be refundable.", "Reg 38"))
    .toEqual({ title: "Security deposit", text: "(1) The issuer shall, before the opening, deposit one per cent.\n(2) The amount in sub-regulation (1) shall be refundable." });
  expect(omittedText("Words without a title.", "Reg 38")).toEqual({ title: "", text: "Words without a title." });
  expect(earlier("as under,- “(e) it has: (i) one; and (ii) two;”")).toBe("“(e) it has:\n(i) one; and\n(ii) two;”");
});

test("the contents: a schedule in pieces is shown once, and typing narrows them", () => {
  const all = chapters([
    { title: "Chapter IX: SME > Part I: ELIGIBILITY", provisions: [{ ref: "Reg 229", title: "Eligibility requirements" }, { ref: "Reg 230", title: "General conditions" }] },
    { title: "Schedule V: FORMATS > Form A", provisions: [{ ref: "Schedule V, Form A", title: "" }] },
    { title: "Schedule VI: DISCLOSURES", provisions: [{ ref: "Schedule VI, Part A", title: "" }] },
    { title: "Schedule V: FORMATS > Form B", provisions: [{ ref: "Schedule V, Form B", title: "" }] },
    { title: "", provisions: [{ ref: "Rule 1", title: "Short title" }, { ref: "Rule 23", title: "" }] },
    { title: "", provisions: [{ ref: "Amendment history, items 1 to 2", title: "" }] },
  ]);
  expect(all.map((c) => `${c.title} ${c.parts.length}`)).toEqual(["Chapter IX: SME 1", "Schedule V: FORMATS 2", "Schedule VI: DISCLOSURES 1", "Rules 1 to 23 1", "Amendment history 1"]);
  expect(["Reg 230", "Reg 230(1)(g)", "Schedule V", "Reg 23", "", "Schedule VI, Part A, item 5"].map((r) => entryOf(all, r))).toEqual(["Reg 230", "Reg 230", "Schedule V, Form A", "", "", "Schedule VI, Part A"]);
  const found = (typed: string) => narrowed(all, typed).flatMap((c) => c.parts.flatMap((p) => p.provisions.map((x) => x.ref)));
  expect(found("230(1)(g)")).toEqual(["Reg 230"]);
  expect(found("Regulation 230")).toEqual(["Reg 230"]);
  expect(found("general cond")).toEqual(["Reg 230"]);
  expect(found("elig")).toEqual(["Reg 229", "Reg 230"]);
  expect(found("sch. v form")).toEqual(["Schedule V, Form A", "Schedule V, Form B"]);
  expect(found("nothing like it")).toEqual([]);
});

test("a mark that runs over two lines is marked in both, and characters outside the basic plane do not move it", () => {
  const text = "😀 one two\nthree four", [got] = lines([{ text, spans: [[6, 15]] }]);          // counted as the server counts: 😀 is one
  expect(got.map((l) => l.pieces.filter((p) => p.marked).map((p) => p.text))).toEqual([["two"], ["three"]]);
});

test("what a later passage repeats of its introduction is shown once", () => {
  const got = lines([{ text: "(2) The contribution shall be as follows:\na) first;\nb) second." }, { text: "(2) The contribution shall be as follows:\nc) third." }]);
  expect(got.map((p) => p.map((l) => `${l.depth}${l.label} ${l.pieces.map((x) => x.text).join("")}`))).toEqual(
    [["0(2) The contribution shall be as follows:", "1a) first;", "1b) second."], ["1c) third."]]);
  expect(lines([{ text: "same" }, { text: "same" }]).map((p) => p.length)).toEqual([1, 1]);       // never an empty passage
});

test("the rows of a table become cells", () => {
  const text = "Fines:\nS. No. | Violation | Fine\n1 | Delay in listing | ₹20,000", start = text.indexOf("Delay");
  const [got] = lines([{ text, spans: [[start, start + 5]] }]);
  const shown = (row: { text: string; marked: boolean }[][]) => row.map((cell) => cell.map((p) => (p.marked ? `<${p.text}>` : p.text)).join(""));
  expect(got[0].cells).toBeUndefined();
  expect(shown(got[1].cells!)).toEqual(["S. No.", "Violation", "Fine"]);
  expect(shown(got[2].cells!)).toEqual(["1", "<Delay> in listing", "₹20,000"]);
});

test("headings in capitals are read more calmly, and names keep theirs", () => {
  expect(calm("Chapter IX: INITIAL PUBLIC OFFER BY SMALL AND MEDIUM ENTERPRISES > Part III: PROMOTERS’ CONTRIBUTION > Minimum promoters’ contribution"))
    .toBe("Chapter IX: Initial public offer by small and medium enterprises > Part III: Promoters’ contribution > Minimum promoters’ contribution");
  expect(calm("Schedule XII: SME IPO UNDER ASBA PART II")).toBe("Schedule XII: SME IPO under ASBA part II");
  expect(calm("Eligibility requirements for an initial public offer")).toBe("Eligibility requirements for an initial public offer");
  expect(calm("NSE")).toBe("NSE");
  expect(calm("Part A – Disclosures in offer document See regulations17, 24(2)(b)")).toBe("Part A – Disclosures in offer document");
  expect(calm("See regulation 47(3)")).toBe("See regulation 47(3)");
  expect([quantity(1, "years"), quantity(3, "years"), quantity(1, "₹ crore"), quantity(0.5, "years"), quantity(20, "%"), quantity(null, "%")]).toEqual(["1 year", "3 years", "₹1 crore", "0.5 years", "20%", "No longer applies"]);
});

test("names and earlier words", () => {
  expect(fullName("Reg 229(2)")).toBe("Regulation 229(2)");
  expect(fullName("Schedule VI, Part A")).toBe("Schedule VI, Part A");
  expect(earlier("as under,- “(e) “associate” means")).toBe("“(e) “associate” means");
  expect(earlier("as ““key managerial personnel” means")).toBe("“key managerial personnel” means");
  expect(earlier("as “institutional trading platform”.")).toBe("“institutional trading platform”.");
  expect(earlier("assigned to")).toBe("assigned to");
});

test("an empty cell keeps its place, and a bar inside a word is no cell", () => {
  expect(cellsOf("Loans |  | 14.75")).toEqual(["Loans", "", "14.75"]);
  expect(cellsOf("Loans | | | 14.75")).toEqual(["Loans", "", "", "14.75"]);
  expect(cellsOf("| Name | Shares |")).toEqual(["", "Name", "Shares", ""]);
  expect(cellsOf("A|B and C| D")).toEqual(["A|B and C| D"]);
  expect([isRow("| Name"), isRow("a | b"), isRow("a|b"), isRow("")]).toEqual([true, true, false, false]);
  const text = "| Pre-offer | | Post-offer", at = text.indexOf("Post");
  const got = lines([{ text, spans: [[at, text.length]] }])[0][0];
  expect(got.cells).toEqual([[], [{ text: "Pre-offer", marked: false }], [], [{ text: "Post-offer", marked: true }]]);
});

import { expect, test } from "@playwright/test";
import { calm, depths, earlier, fullName, lines } from "../../lib/clauses";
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

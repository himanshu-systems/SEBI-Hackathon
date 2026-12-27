import type { Page } from "@playwright/test";
import { API, company, draft, expect, filed, fits, kept, test } from "./base";
import { askLink } from "../../lib/ask";
import { EXAMPLES } from "../../components/ask/examples";

/* Questions: every answer is shown in the words of its source, says what kind of source that is, and what nothing answers is
   declined. The AI is played by the test: what is tested is what the page makes of it. */

const box = (page: Page) => page.getByLabel("Your question");
const answer = (page: Page) => page.locator(".ak-card:not(.ak-wait)");
const title = (page: Page) => page.locator("#ak-title");

test("a question is answered in the words of the law, and can be sent as a link", async ({ page, open }) => {
  const asked: string[] = [];
  page.on("request", (r) => asked.push(r.url()));
  await open("/ask");
  await box(page).fill("How much must the promoters keep after the issue?");
  await box(page).press("Enter");
  await expect(title(page)).toHaveText("How much must the promoters keep after the issue?");
  await expect(answer(page)).toContainText("20%");
  const source = answer(page).locator(".as").first();
  await expect(source).toContainText("ICDR, Regulation 236(1)");
  await expect(source).toContainText("In force");
  await expect(source).toContainText("The promoters of the issuer shall hold at least twenty per cent. of the post-issue capital");
  await expect(answer(page)).toContainText("No AI was used");
  await expect(box(page)).toBeFocused();                                       // the next question can be typed at once
  await expect(page.locator(".ak-main [role=status]").first()).toContainText("Answered from");
  await expect(page).toHaveTitle(/How much must the promoters keep/);

  // the question is in the address, and in no request: nobody's log has it
  expect(page.url()).toContain("#q=");
  expect(asked.filter((u) => /promoters/i.test(u))).toEqual([]);

  await page.reload();
  await expect(title(page)).toHaveText("How much must the promoters keep after the issue?");
  await source.getByRole("link", { name: "Read it in its place" }).click();
  await expect(page.locator("#law-title")).toContainText("Regulation 236(1)");
  await page.goBack();
  await expect(title(page)).toHaveText("How much must the promoters keep after the issue?");
  await fits(page);
});

test("Back leads to the question before, and earlier questions can be asked again", async ({ page, open }) => {
  await open("/ask");
  await page.getByRole("link", { name: "How long are the promoters' shares locked in?" }).click();
  await expect(answer(page)).toContainText("Regulation 238");
  await expect(box(page)).toHaveValue("How long are the promoters' shares locked in?");
  await box(page).fill("Can we use the money to repay a loan from a promoter?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(answer(page)).toContainText("Regulation 230(3)".slice(0, 14));
  await page.goBack();
  await expect(title(page)).toHaveText("How long are the promoters' shares locked in?");
  await expect(box(page)).toHaveValue("How long are the promoters' shares locked in?");
  const before = page.getByRole("complementary").getByRole("listitem");
  await expect(before).toHaveCount(2);
  await before.getByText("Can we use the money").click();
  await expect(title(page)).toHaveText("Can we use the money to repay a loan from a promoter?");
  await page.getByRole("button", { name: "Clear the list" }).click();
  await expect(before).toHaveCount(0);
  await page.goBack(); await page.goBack();
  await expect(page.getByRole("heading", { name: "The law" })).toBeVisible();              // where it began: questions to begin with
});

test("Enter sends, but not while a word is being put together, and nothing is sent without words", async ({ page, open }) => {
  let sent = 0;
  await page.route(`${API}/api/ask`, (r) => { sent++; return r.continue(); });
  await open("/ask");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(box(page)).toBeFocused();
  await box(page).fill("   ");
  await box(page).press("Enter");
  await box(page).fill("प्रमोटर का");
  await box(page).evaluate((e) => e.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true, isComposing: true })));
  await box(page).press("Shift+Enter");
  await expect(box(page)).toHaveValue(/\n/);
  expect(sent).toBe(0);
  await box(page).fill("x".repeat(800));
  await expect(box(page)).toHaveValue("x".repeat(600));
  await expect(page.getByText("600 of 600 characters")).toBeVisible();
});

test("the draft answers questions about the company, and a value can be corrected on the spot", async ({ page, open }) => {
  await open(askLink("Who is the registrar to our issue?"), { issuer: company("demo-norspin") });
  await expect(answer(page).locator(".is-first")).toContainText("Maashitla Securities Private Limited");
  await answer(page).getByRole("button", { name: "Change: Registrar to the issue" }).click();
  const field = answer(page).getByLabel("Name of the firm");
  await expect(field).toHaveValue("Maashitla Securities Private Limited");
  await field.fill("Another Registrar Private Limited");
  await kept(page, (d) => d.intermediaries.registrar.name, "Another Registrar Private Limited");
  await expect(answer(page).getByText("Your draft changed since this answer")).toBeVisible();
  await expect(field).toBeVisible();                                           // the field does not vanish under the reader's hands
  await answer(page).getByRole("button", { name: "Ask again" }).click();
  await expect(answer(page).locator(".is-first")).toContainText("Another Registrar Private Limited");
  await expect(answer(page).getByText("changed since this answer")).toHaveCount(0);
});

test("a file answers with its table, its heads and its page", async ({ page, open }) => {
  const key = await filed("Norspin-Restated-Financials-Extract.pdf");
  await open(askLink("What was the profit after tax in Fiscal 2025?", "documents"), { key });
  const source = answer(page).locator(".as").first(), table = source.getByRole("table");
  await expect(source).toContainText("Norspin-Restated-Financials-Extract.pdf, page 1");
  await expect(source).toContainText("Your file");
  await expect(table.getByRole("columnheader")).toHaveText(["Particulars", /January 31, 2026/, "Fiscal 2025", "Fiscal 2024", "Fiscal 2023"]);
  await expect(table.getByRole("row", { name: /Profit after tax/ }).locator("mark")).toHaveCount(5);
  await expect(source.locator("mark", { hasText: "CIN" })).toHaveCount(0);
  await source.getByRole("button", { name: "See the page" }).click();
  await expect(page.getByRole("dialog").getByRole("img")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("what nothing answers is declined, with ways to go on", async ({ page, open }) => {
  await open(askLink("How do I bake a cake?", "law"));
  await expect(answer(page)).toContainText("Nothing here answers this in the law.");
  await expect(answer(page).locator(".as:visible")).toHaveCount(0);
  await answer(page).getByRole("button", { name: "Look in everything" }).click();
  await expect(answer(page)).toContainText("Nothing here answers this.");
  await expect(answer(page).getByRole("link", { name: "upload your papers" })).toBeVisible();
  await page.goto(askLink("What is our revenue?", "documents"));
  await expect(answer(page)).toContainText("There are no documents to search yet");
});

test("what is only decided or proposed is never shown as law", async ({ page, open }) => {
  await open(askLink("Is market making being removed?"));
  const decided = answer(page).locator(".as").first();
  await expect(decided).toContainText("Decided, not yet law");
  await expect(decided).not.toContainText("In force");
  await expect(answer(page).getByLabel("What will change")).toContainText("Compulsory market making ends");
  await expect(answer(page)).toContainText("Today's rule applies until it is published in the Gazette".replace("'", "’"));
  await expect(answer(page).locator(".as", { hasText: "Regulation 261" })).toContainText("In force");
});

test("every question offered at the start is answered", async ({ page, open }) => {
  const all = EXAMPLES.flatMap((g) => g.questions);
  expect(all.length).toBeGreaterThan(12);
  await open("/ask", { issuer: company("demo-norspin") });
  await expect(page.locator(".ak-examples").getByRole("link")).toHaveCount(all.length);
  for (const q of all) {
    await page.locator(".ak-examples").getByRole("link", { name: q.question, exact: true }).click();
    await expect(title(page)).toHaveText(q.question);
    await expect(answer(page)).toContainText("No AI was used");                       // only shown under an answer
    await page.goBack();
  }
});

/** The server as it is with an AI connected. `write` plays the second, written answer. */
async function withAi(page: Page, write: (first: any) => Promise<any> | any) {
  const engine = { provider: "Test AI", model: "test-1", live: true };
  await page.route(`${API}/api/ai/status`, (r) => r.fulfill({ json: engine }));
  await page.route(`${API}/api/ask`, async (r) => {
    const body = r.request().postDataJSON(), real = await r.fetch({ postData: JSON.stringify({ ...body, write: false }) }), first = await real.json();
    if (!body.write) return r.fulfill({ response: real, json: { ...first, engine } });
    const more = await write(first);
    return more ? r.fulfill({ response: real, json: { ...first, engine, ...more } }) : r.abort();
  });
}

test("every sentence the AI wrote leads to the words that prove it", async ({ page, open }) => {
  const quote = "The promoters of the issuer shall hold at least twenty per cent. of the post-issue capital";
  await withAi(page, (first) => ({ written: {
    sentences: [{ text: "The promoters must keep at least 20%.", source: 1, quote, at: [[4, 4 + quote.length]] }], missing: "Whether this applies to your company.",
    dropped: [{ text: "They must keep 30%.", why: "the figure 30 is not in the source" }], engine: { provider: "Test AI", model: "test-1", live: true }, language: "en", sources: [],
  } }));
  await open(askLink("How much must the promoters keep after the issue?"));
  const text = page.getByRole("region", { name: "Short answer" });
  await expect(text).toContainText("The promoters must keep at least 20%.");
  await expect(text).toContainText("Written by AI (test-1)");
  await expect(text).toContainText("Whether this applies to your company.");
  await expect(answer(page)).not.toContainText("No AI was used");
  await expect(text.getByText("They must keep 30%.")).toBeHidden();
  await text.getByText("1 sentence left out").click();
  await expect(text.getByText("They must keep 30%.")).toBeVisible();
  await expect(text).toContainText("the figure 30 is not in the source");
  await text.getByRole("button", { name: /^Source 1: ICDR, Regulation 236/ }).click();
  await expect(page.locator("#as-1")).toBeFocused();
  await expect(page.locator("#as-1 mark").first()).toBeVisible();
  expect((await page.locator("#as-1 mark").allTextContents()).join("")).toContain("shall hold at least twenty per cent.");
});

test("the sources are there before the AI has written anything, and stay when it fails or is stopped", async ({ page, open }) => {
  let go = () => {}, gate = new Promise<void>((done) => { go = done; });
  await withAi(page, async () => { await gate; return { writtenProblem: "The AI did not answer in time." }; });
  await open(askLink("How much must the promoters keep after the issue?"));
  await expect(answer(page)).toContainText("Writing a short answer from these sources.");
  await expect(answer(page).locator(".as").first()).toContainText("twenty per cent.");
  go();
  await expect(answer(page)).toContainText("The AI did not answer in time.");
  await expect(answer(page).locator(".as").first()).toContainText("twenty per cent.");

  gate = new Promise(() => {});                                                // and now it never does
  await box(page).fill("How long are the promoters' shares locked in?");
  await box(page).press("Enter");
  await expect(answer(page)).toContainText("Writing a short answer");
  await answer(page).getByRole("button", { name: "Stop" }).click();
  await expect(answer(page)).toContainText("Stopped.");
  await expect(answer(page).locator(".as").first()).toContainText("locked-in for a period of three years");
  await answer(page).getByRole("button", { name: "Write the short answer" }).click();
  await expect(answer(page)).toContainText("Writing a short answer");
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("nothing goes to the AI once it is switched off, and that is remembered", async ({ page, open }) => {
  let written = 0;
  await withAi(page, () => { written++; return { writtenProblem: "x" }; });
  await open("/ask");
  await expect(page.getByText("are then sent to Test AI")).toBeVisible();
  await page.getByLabel("Also write a short answer with AI").uncheck();
  await expect(page.getByText("are then sent to Test AI")).toHaveCount(0);
  await page.reload();
  await expect(page.getByLabel("Also write a short answer with AI")).not.toBeChecked();
  await box(page).fill("How much must the promoters keep after the issue?");
  await box(page).press("Enter");
  await expect(answer(page)).toContainText("No AI was used");
  expect(written).toBe(0);
});

test("the answer can be copied with its sources", async ({ page, open, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await open(askLink("How much must the promoters keep after the issue?"));
  await answer(page).getByRole("button", { name: "Copy the answer with its sources" }).click();
  await expect(answer(page).getByText("Copied")).toBeVisible();
  const text = await page.evaluate(() => navigator.clipboard.readText());
  for (const words of ["How much must the promoters keep after the issue?", "ICDR, Regulation 236(1)", "(In force)", "at least twenty per cent.", "https://www.sebi.gov.in"]) expect(text).toContain(words);
});

test("when the server cannot be reached the question is not lost", async ({ page, open, expectFailure }) => {
  expectFailure("503 /api/ask");
  let down = true;
  await page.route(`${API}/api/ask`, (r) => (down ? r.fulfill({ status: 503, json: { detail: "The server is being updated." } }) : r.continue()));
  await open("/ask");
  await box(page).fill("How much must the promoters keep after the issue?");
  await box(page).press("Enter");
  await expect(page.getByText("The question could not be answered")).toBeVisible();
  await expect(box(page)).toHaveValue("How much must the promoters keep after the issue?");
  down = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(answer(page)).toContainText("Regulation 236(1)");
  expect((await draft(page)).issuer).toBeUndefined();                             // asking never begins a draft
});

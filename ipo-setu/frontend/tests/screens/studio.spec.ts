import { readFileSync } from "node:fs";
import { join } from "node:path";
import { alert, company, draft, expect, kept, step, test } from "./base";

/* The steps after the form, done the way a company and its banker do them. */

const FILES = join(__dirname, "../../../../norspin-drhp-test/uploads");
const number = (text: string | null) => Number(/\d[\d,]*/.exec(text ?? "")?.[0].replace(/,/g, "") ?? NaN);

test("worklist: a question is answered on the spot and leaves the list when it is closed", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-norspin"), step: 1 });
  const total = page.locator(".st-count b"), task = page.getByRole("button", { name: /^The authorised capital, the securities premium/ });
  await expect(task).toBeVisible();
  const before = number(await total.textContent());
  await task.click();
  await expect(page.locator(".ask-say")).toContainText("securities premium account");
  await page.getByLabel(/^Securities premium account/).fill("0");
  await kept(page, (d) => d.capitalStructure.securitiesPremiumMn, 0);
  await expect(task, "the question stays while it is open").toBeVisible();
  await task.click();
  await expect(task).toHaveCount(0);
  expect(number(await total.textContent())).toBe(before - 1);
});

test("worklist: the kinds of tasks can be told apart", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian"), step: 1 });
  const all = page.locator(".fold");
  await expect(all.first()).toBeVisible();
  const kinds = page.getByRole("group", { name: "What kind of task" }), whole = number(await kinds.getByRole("button", { name: /^All/ }).textContent());
  expect(await all.count()).toBe(whole);
  let sum = 0;
  for (const name of [/^Papers to fetch/, /^Details to enter/, /^Texts to write/]) {
    const button = kinds.getByRole("button", { name });
    await button.click();
    const n = number(await button.textContent());
    if (n) await expect(all).toHaveCount(n);
    sum += n;
  }
  expect(sum).toBe(whole);
});

test("papers: a status is kept, counted, and there after a reload", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian"), step: 3 });
  const here = page.locator(".st-count b");
  await expect(here).toBeVisible();
  const before = number(await here.textContent()), paper = page.locator(".fold").filter({ hasText: "Not asked for yet" }).first();
  const title = await paper.locator(".fold-name").textContent();
  await paper.locator(".fold-head").click();
  await page.locator(".pp-seg").getByRole("button", { name: "Received" }).click();
  await expect.poll(async () => number(await here.textContent())).toBe(before + 1);
  await page.reload();
  await expect.poll(async () => number(await here.textContent())).toBe(before + 1);
  await page.getByRole("button", { name: /^All \d+/ }).click();
  await expect(page.locator(".fold").filter({ hasText: title! }).first()).toContainText(/Received|missing/);
});

test("papers: a file uploaded for a paper marks it as received, and is read", async ({ page, open }) => {
  await open("/studio", { issuer: company("pragyawan"), step: 3 });
  const paper = page.locator(".fold").filter({ hasText: "Not asked for yet" }).first();
  await paper.locator(".fold-head").click();
  await page.locator(".pp input[type=file]").setInputFiles(join(FILES, "Norspin-Company-Particulars.pdf"));
  await expect(page.locator(".pp-files")).toContainText("Norspin-Company-Particulars.pdf");
  await expect(page.locator(".pp-files")).toContainText("Read", { timeout: 40_000 });
  await expect(page.locator(".pp-seg").getByRole("button", { name: "Received" })).toHaveAttribute("aria-pressed", "true");
  await page.locator(".pp-files").getByRole("button").click();
  const viewer = page.getByRole("dialog");
  await expect(viewer.locator("img")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(viewer).toHaveCount(0);
});

test("accounts: a year is added, filled in and removed", async ({ page, open }) => {
  const own = company("demo-meridian");
  own.financials.periods = own.financials.periods.slice(0, 2);
  await open("/studio", { issuer: own, step: 2 });
  await page.getByLabel("Add a year").selectOption("FY2024");
  await page.locator(".yr-add").getByRole("button", { name: "Add" }).click();
  await kept(page, (d) => d.financials.periods.map((p: any) => [p.periodId, p.endDate]).at(-1), ["FY2024", "2024-03-31"]);
  await page.getByLabel(/^Profit after tax, Fiscal 2024/).fill("(12.5)");                 // a loss, the way accounts print it, in lakh
  await kept(page, (d) => d.financials.periods[2].patMn, -1.25);
  await page.getByRole("columnheader", { name: /Fiscal 2024/ }).getByRole("button", { name: "Remove" }).click();
  await kept(page, (d) => d.financials.periods.length, 3);
  await page.getByRole("button", { name: "Remove it" }).click();
  await kept(page, (d) => d.financials.periods.map((p: any) => p.periodId), ["FY2026", "FY2025"]);
});

test("checks: an answer is taken into account as soon as the question is closed", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-norspin"), step: 4 });
  const todo = page.getByRole("button", { name: /^To do \d+/ }), row = page.locator(".fi").filter({ hasText: "EL-14" });
  await expect(row).toBeVisible();
  const before = number(await todo.textContent());
  await row.getByRole("button", { name: "Answer here" }).click();
  await row.getByText("Yes", { exact: true }).click();
  await kept(page, (d) => d.capitalStructure.requiredHoldingsDematerialised, true);
  await row.getByRole("button", { name: "Close" }).click();
  await expect(row).toHaveCount(0);
  await expect(todo).toHaveText(`To do ${before - 1}`);
  await page.getByRole("button", { name: /^Passed \d+/ }).click();
  await expect(row).toBeVisible();
});

test("texts: nothing is taken into the document without a name, and accepted text follows the data", async ({ page, open }) => {
  const own = company("demo-meridian");
  delete own.narrative;
  await open("/studio", { issuer: own, step: 5 });
  await page.getByRole("button", { name: "Draft the texts" }).click();
  const summary = page.locator(".nt").filter({ hasText: "Summary of our business" });
  await summary.getByRole("button", { name: "Accept this text" }).click();
  await expect(alert(page)).toContainText("Write your name first");
  await kept(page, (d) => d.narrative, undefined);
  await page.getByLabel("Read and accepted by").fill("Meera Shah");
  await summary.getByRole("button", { name: "Accept this text" }).click();
  await expect(summary).toContainText("In your document");
  await expect(summary).toContainText("Accepted by Meera Shah");
  await kept(page, (d) => /\{\{.+\}\}/.test(JSON.stringify(d.narrative.businessOverview.paragraphs)), true);
  // the figure that stands in the text is corrected from the text itself
  await summary.locator("button.src", { hasText: "₹96.32 million" }).click();
  await summary.getByRole("button", { name: "Open the field" }).click();
  await expect(summary.getByLabel("Profit after tax, ₹ million"), "the box speaks the unit of the sentence").toHaveValue("96.32");
  await summary.getByLabel("Profit after tax, ₹ million").fill("104.5");
  await expect(summary.locator("button.src", { hasText: "₹104.50 million" })).toBeVisible();
  await expect(summary.locator("button.src", { hasText: "₹96.32 million" })).toHaveCount(0);
});

test("texts: an invented figure is marked, and unfinished work is still there after a reload", async ({ page, open }) => {
  const own = company("demo-meridian");
  delete own.narrative;
  await open("/studio", { issuer: own, step: 5 });
  const industry = page.locator(".nt").filter({ hasText: "Industry overview" });
  await industry.getByRole("button", { name: "write it yourself" }).click();
  await industry.getByLabel("Text", { exact: true }).fill("The market was worth ₹98,765 crore last year, and we are the largest company in it.");
  await expect.poll(async () => JSON.stringify((await draft(page)).writing ?? "")).toContain("98,765");
  await page.reload();
  await industry.getByRole("button", { name: "Check it" }).click();
  await expect(industry.locator("mark.unsrc")).toContainText("98,765");
  await expect(industry.getByRole("button", { name: "Accept it as it is" })).toBeVisible();
  await industry.getByRole("button", { name: "Back to editing" }).click();
  await expect(industry.getByLabel("Text", { exact: true })).toHaveValue(/98,765/);
});

test("texts: every false sentence of the test is found, and none is kept", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian"), step: 5 });
  await page.getByRole("button", { name: "Test the checks with false sentences" }).click();
  await expect(page.getByText("All of them were found and left out.", { exact: false })).toBeVisible({ timeout: 30_000 });
  const listed = page.locator(".nt-obj").filter({ hasText: "See each of them" });
  await listed.locator("summary").click();
  expect(await listed.locator("li").count()).toBeGreaterThanOrEqual(8);
  expect((await draft(page)).narrative).toBeUndefined();
});

test("documents: both are downloaded as Word files under the company's name", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian"), step: 6 });
  for (const [i, name] of ["Meridian-Precision-Components-Limited-DRHP.docx", "Meridian-Precision-Components-Limited-DAP.docx"].entries()) {
    const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download as Word file" }).nth(i).click()]);
    expect(file.suggestedFilename()).toBe(name);
    const bytes = readFileSync((await file.path())!);
    expect(bytes.subarray(0, 2).toString(), "a Word file is a zip file").toBe("PK");
    expect(bytes.length).toBeGreaterThan(20_000);
    await expect(page.getByText(`${name} (`, { exact: false })).toBeVisible();
  }
  await expect(page.locator("ol.steps").getByRole("button", { name: "Generate (done)" })).toBeVisible();
});

test("review: approvals and ticks are written down, and changed data asks for a second reading", async ({ page, open }) => {
  await open("/studio", { issuer: company("demo-meridian"), step: 7 });
  await page.getByLabel("You are").fill("Rohan Iyer, Example Capital");
  const chapter = page.locator(".st .fold").filter({ hasText: /Capital Structure/i }).first();
  await chapter.locator(".fold-head").click();
  await chapter.getByLabel("Comment").fill("Checked against the share register.");
  await chapter.getByRole("button", { name: "Approve" }).click();
  await expect(chapter.locator(".fold-head")).toContainText("Approved");
  await expect(chapter).toContainText("Checked against the share register.");
  await expect(page.locator(".rv-tiles")).toContainText("1 of 36");
  await page.locator(".ddrow input").first().click();                                      // ticked only once the server has it
  await expect(page.locator(".ddrow").first()).toContainText("Ticked by Rohan Iyer, Example Capital");
  await expect(page.getByRole("button", { name: "Certify the due diligence" })).toBeDisabled();
  await expect(page.locator(".gatebar")).toContainText("Not ready to certify");
  await page.getByRole("button", { name: "Record of everything done here" }).click();
  await expect(page.locator(".auditrow").first()).toContainText("Rohan Iyer");
  // the company changes a figure of that chapter afterwards
  await page.evaluate(() => { const d = JSON.parse(localStorage.getItem("ipo-studio-draft")!); d.issuer.capitalStructure.authorizedCapitalMn += 10; localStorage.setItem("ipo-studio-draft", JSON.stringify(d)); });
  await page.reload();
  await expect(chapter.locator(".fold-head")).toContainText("Changed");
  await expect(page.getByText("1 chapter has changed since it was approved", { exact: false })).toBeVisible();
});

test("a server that does not answer is said, and the draft is not lost", async ({ page, open, expectFailure }) => {
  expectFailure("503 /api/validate");
  let down = true;
  await page.route("**/api/validate", (route) => (down ? route.fulfill({ status: 503, body: "upstream" }) : route.fallback()));
  await open("/studio", { issuer: company("demo-norspin"), step: 4 });
  await expect(page.getByText("The checks did not run")).toBeVisible();
  await expect(page.getByText("The server is busy or restarting.", { exact: false })).toBeVisible();
  down = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator(".fi").first()).toBeVisible();
  await step(page, "Issuer");
  await expect(page.getByLabel("Company name").first()).toHaveValue(/Norspin/i);
});

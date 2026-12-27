import { ChildProcess, spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { alert, API, company, expect, fits, test } from "./base";

/* The law: every provision can be opened however somebody writes it, says what it is, and what is not law is never
   shown as if it were. */

const at = (source: string, ref: string, find = "") => `/law?${new URLSearchParams({ source, ref, ...(find ? { find } : {}) })}`;

test("a provision opens however its number is written", async ({ page, open }) => {
  await open("/law");
  const box = page.getByLabel("Provision, or a word of its title"), title = page.locator("#law-title");
  for (const [typed, name] of [["229 (2)", "Regulation 229(2)"], ["Regulation 230", "Regulation 230"], ["schedule vi part a", "Schedule VI, Part A"], ["विनियम 236", "Regulation 236"]]) {
    await box.fill(typed);
    await box.press("Enter");
    await expect(title).toContainText(name);
    await expect(title).toBeFocused();                      // who cannot see the page hears where they are now
    await expect(box).toHaveValue("");
  }
  await expect(page).toHaveTitle(/Regulation 236/);
  await expect(page.getByText("The promoters of the issuer shall hold at least twenty per cent.")).toBeVisible();
  await page.goBack();
  await expect(title).toContainText("Schedule VI, Part A");
  await fits(page);
});

test("a word of a title narrows the contents, and a chapter leads to its provisions", async ({ page, open, expectFailure }) => {
  expectFailure("404 /api/law/provision");                                          // "no such thing at all"
  await open("/law");
  const box = page.getByLabel("Provision, or a word of its title"), list = page.getByRole("navigation", { name: "What is in ICDR" });
  await box.fill("lock-in");
  await expect(list.getByRole("link", { name: /Reg 238/ })).toBeVisible();
  await expect(list.getByRole("link", { name: /Reg 229/ })).toHaveCount(0);
  await list.getByRole("link", { name: /Reg 238/ }).click();
  await expect(page.locator("#law-title")).toContainText("Regulation 238");
  await expect(list.locator("[aria-current]")).toContainText("Reg 238");
  await page.getByRole("link", { name: /^After/ }).click();
  await expect(page.locator("#law-title")).toContainText("Regulation 239");
  await box.fill("no such thing at all");
  await box.press("Enter");
  await expect(page.getByText("ICDR has nothing called “no such thing at all”")).toBeVisible();
  await expect(page.getByRole("link", { name: "ask it as a question" })).toHaveAttribute("href", "/ask#q=no+such+thing+at+all&in=law");
  await expect(page.locator("#law-title")).toContainText("Regulation 239");           // what was open stays open
});

test("what is asked for and does not exist is said, and never replaced silently", async ({ page, open, expectFailure }) => {
  await open(at("icdr-2018", "Reg 230(9)"));
  await expect(page.getByText("ICDR has no Regulation 230(9)")).toBeVisible();
  await expect(page.locator("#law-title")).toContainText("Regulation 230");
  expectFailure("404 /api/law/provision");
  await page.goto(at("icdr-2018", "Reg 999"));
  await expect(page.getByText("ICDR has no Regulation 999.")).toBeVisible();
  await expect(page.getByLabel("Provision, or a word of its title")).toBeVisible();
});

test("a regulation that was taken out says since when, and what it said", async ({ page, open }) => {
  await open(at("icdr-2018", "Reg 38"));
  await expect(page.locator("#law-title")).toHaveText("Regulation 38. Security deposit");
  await expect(page.locator(".lr-meta")).toContainText("No longer law");
  await expect(page.locator(".lr-meta")).not.toContainText("In force");
  await expect(page.getByText("It was taken out with effect from 18 May 2024")).toBeVisible();
  await expect(page.locator(".lr-text")).toContainText("deposit with the designated stock exchange, an amount calculated at the rate of one per cent.");
});

test("a clause stands out in its regulation, with the checks and the numbers that rest on it", async ({ page, open }) => {
  await open(at("icdr-2018", "Reg 236"));
  await expect(page.locator(".lr-numbers")).toContainText("Least the promoters must hold after the issue");
  await expect(page.locator(".lr-numbers")).toContainText("20%");
  await expect(page.locator(".lr-checks")).toContainText("OS-03");
  await page.goto(at("icdr-2018", "Reg 230(1)(g)"));
  const asked = page.locator(".lt-line.is-asked");
  await expect(asked.first()).toContainText("(g)");
  await expect(page.locator(".lt-line", { hasText: "firm arrangements of finance" }).first()).not.toHaveClass(/is-asked/);
  // what SEBI has decided to change here is above it, and marked as not yet law
  await expect(page.getByLabel("What SEBI has decided to change here")).toContainText("Decided, not yet law");
});

test("the words a link quotes are marked, and it is said when they are not there", async ({ page, open }) => {
  await open(at("icdr-2018", "Reg 230(2)", "shall not exceed fifteen per cent. of the amount being raised by the issuer"));
  await expect(page.locator(".lr-text mark").first()).toBeVisible();
  expect((await page.locator(".lr-text mark").allTextContents()).join(" ")).toContain("fifteen per cent.");
  await expect(page.locator(".lr-text mark").first()).toBeInViewport();
  await page.goto(at("icdr-2018", "Reg 230(2)", "words that nobody ever wrote into a law"));
  await expect(page.getByText("The quoted words were not found here")).toBeVisible();
});

test("tables keep every figure under its head", async ({ page, open }) => {
  await open(at("icdr-2018", "Schedule III"));
  const table = page.locator(".lt-table", { hasText: "A flat charge of one lakh rupees" }).first();
  await expect(table.locator("thead th")).toHaveText([/Size of the issue/, /^Amount \/ Rate of fees$/, /within one year after expiry/]);
  await expect(table.locator("tbody tr").nth(1).locator("td")).toHaveText([/More than ten crore rupees/, /^0\.1 per cent\. of the issue size\.$/, /^0\.05 per cent of the issue size\.$/]);
});

test("a circular opens by its page, a note is never taken for the law", async ({ page, open }) => {
  await open(at("mc-icdr-2026", "Page 16"));
  await expect(page.locator("#law-title")).toContainText("Page 16 of 138");
  await expect(page.getByRole("link", { name: /On SEBI’s site, page 16/ })).toHaveAttribute("href", /#page=16$/);
  await page.getByRole("button", { name: "Text: ICDR Master Circular" }).click();
  await page.keyboard.type("Project notes, st");
  await page.keyboard.press("Enter");
  await expect(page.locator("#law-title")).toBeFocused();
  await expect(page.locator(".lr-meta")).toContainText("Our notes, not law");
  await page.getByRole("navigation", { name: /What is in/ }).getByRole("link", { name: "How long does an SME IPO take" }).click();
  await expect(page.locator(".lr-text")).toContainText("It is neither law nor SEBI's words.");
  await expect(page.getByRole("link", { name: /On SEBI’s site/ })).toHaveCount(0);
  await page.goto(at("sebi-board-2026-12-22", ""));
  await expect(page.locator(".lr-meta")).toContainText("Decided, not yet law");
});

test("what a clause said before is one click away", async ({ page, open }) => {
  await open(at("icdr-2018", "Reg 230(2)"));
  const was = page.locator(".lt-was", { hasText: "8 Mar 2025" }).first();
  await was.locator("summary").click();
  await expect(was).toContainText("with effect from 8 Mar 2025");
  await expect(was.locator(".lt-prior").first()).toHaveText("In place of twenty five");
});

test("the decided changes are shown for this company, and as not yet law", async ({ page, open }) => {
  await open("/law?view=changes", { issuer: company("demo-meridian") });
  await expect(page.getByText("Decided on 22 Dec 2026, not yet law").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: /What this would change for / })).toBeVisible();
  const rows = page.locator(".lc-one", { has: page.locator(".lc-pair") });
  await expect(rows.first()).toBeVisible();
  await expect(page.getByText("Easier for you", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("Harder for you", { exact: true }).first()).toBeVisible();
  await fits(page);
});

test("every number names the words it was taken from", async ({ page, open }) => {
  await open("/law?view=numbers");
  await expect(page.locator(".ln-row").first()).toBeVisible();
  for (const row of await page.locator(".lc-card", { hasText: "From the law" }).locator(".ln-row").all()) await expect(row.locator("blockquote")).not.toBeEmpty();
  await page.getByLabel("Find a number").fill("lock-in");
  await expect(page.locator(".ln-row").first()).toContainText(/lock/i);
  expect(await page.locator(".ln-row").count()).toBeLessThan(12);
  await page.locator(".ln-row").first().getByRole("link").click();
  await expect(page.locator("#law-title")).toContainText("Regulation 238");
  await page.goBack();
  await page.getByLabel("Find a number").fill("something nobody wrote");
  await page.getByRole("button", { name: "Show all" }).click();
  await expect(page.getByRole("status").filter({ hasText: "numbers in use" })).toBeVisible();
});

test("when the law library does not answer, the page says so and tries again", async ({ page, open, expectFailure }) => {
  expectFailure("503 /api/law/sources");
  let down = true;
  await page.route(`${API}/api/law/sources`, (r) => (down ? r.fulfill({ status: 503, contentType: "application/json", headers: { "access-control-allow-origin": "*" }, body: '{"detail":"The server is starting."}' }) : r.continue()));
  await open("/law");
  await expect(alert(page).first()).toContainText("The law library could not be loaded");
  down = false;
  await page.getByRole("button", { name: "Try again" }).first().click();
  await expect(page.getByRole("heading", { name: "Where an SME issue is regulated" })).toBeVisible();
});

/* ------------------------------------------------------ the day SEBI changes a text */

test.describe("when SEBI has amended the regulations", () => {
  let server: ChildProcess | undefined, folder = "", address = "";
  test.beforeAll(async () => {
    const port = await new Promise<number>((ok) => { const s = createServer().listen(0, "127.0.0.1", () => { const { port } = s.address() as { port: number }; s.close(() => ok(port)); }); });
    folder = mkdtempSync(join(tmpdir(), "ipo-setu-amended-"));
    address = `http://127.0.0.1:${port}`;
    server = spawn(process.env.PYTHON ?? "python", ["tests/amended_server.py", String(port), folder], { cwd: join(__dirname, "../../../backend"), stdio: "inherit" });
    await expect.poll(() => fetch(`${address}/api/ai/status`).then((r) => r.ok, () => false), { timeout: 40_000 }).toBe(true);
  });
  test.afterAll(async () => {
    if (server && server.exitCode === null) { const gone = new Promise((ok) => server!.once("exit", ok)); server.kill(); await gone; }
    if (folder) rmSync(folder, { recursive: true, force: true });
  });

  test("it is noticed, explained word for word, and used only after a person has confirmed it", async ({ page, open, expectFailure }) => {
    // the site asks this second server, where SEBI has just published a new text
    await page.route(`${API}/**`, (r) => r.continue({ url: r.request().url().replace(API, address) }));
    const ownMoney = async (): Promise<{ severity: string; message: string }> => {
      const all = await (await fetch(`${address}/api/validate`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(company("demo-norspin")) })).json();
      return all.findings.find((f: any) => f.ruleId === "OS-01" || f.rule_id === "OS-01");
    };
    expect((await ownMoney()).severity).toBe("GREEN");

    await open("/law?view=updates", { issuer: company("demo-norspin") });
    await expect(page.getByText("Not checked yet since this server was set up.")).toBeVisible();
    await page.getByRole("button", { name: "Check SEBI’s site now" }).click();

    // what changed, word for word, and what rests on it
    const card = page.locator(".lc-card", { hasText: "the text of 15 Jan 2027" });
    await expect(card).toBeVisible({ timeout: 40_000 });
    const first = card.locator(".lc-one").first();
    await expect(first).toContainText("Reg 230");
    await expect(first.locator("del").first()).toHaveText(/fifteen/);
    await expect(first.locator("ins").first()).toHaveText(/ten/);
    await expect(first).toContainText("OS-01");
    await expect(page.getByRole("button", { name: "Updates (1 open)" })).toBeVisible();
    expect((await ownMoney()).severity).toBe("AMBER");             // neither passed nor failed on words nobody has read

    // only who has the key can confirm it
    expectFailure("403 /api/law/updates/icdr-2018/adopt");
    const read = card.locator("form", { hasText: "I have read these changes" }), use = read.getByRole("button", { name: "Use the new text" });
    await expect(use).toBeDisabled();
    await read.getByLabel("Your name").fill("Asha Rao");
    await read.getByLabel("Administrator key").fill("a guess");
    await use.click();
    await expect(alert(read as any).first()).toBeVisible();
    await read.getByLabel("Administrator key").fill("only-for-tests");
    await use.click();
    await expect(card.getByText("Confirmed by Asha Rao")).toBeVisible();

    // each number the change moved is confirmed with the words that say so
    for (const [name, value] of [["Largest amount for general corporate purposes", "10"], ["Ceiling on general corporate purposes", "3"]]) {
      const form = card.locator("form", { hasText: name });
      await expect(form.getByLabel(/^New value/)).toHaveValue(value);
      await form.getByLabel("In force from").fill("2026-12-01");
      await form.getByRole("button", { name: "Use this number" }).click();
      await expect(card.getByText(`${name}`).first()).toBeVisible();
      await expect(form).toHaveCount(0);
    }
    await expect(page.getByRole("button", { name: "Updates", exact: true })).toBeVisible();
    const now = await ownMoney();
    expect(now.message).toContain("10%");
    expect(now.message).not.toContain("15%");

    // and the text to read is the new one
    await page.getByRole("button", { name: "Read", exact: true }).click();
    await page.getByLabel("Provision, or a word of its title").fill("230A");
    await page.getByLabel("Provision, or a word of its title").press("Enter");
    await expect(page.locator(".lr-text")).toContainText("Every issuer shall keep a website.");
    await expect(page.locator(".lr-meta")).toContainText("as amended up to 15 Jan 2027");
  });
});

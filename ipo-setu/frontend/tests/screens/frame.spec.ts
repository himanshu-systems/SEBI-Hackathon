import { readFileSync, writeFileSync } from "node:fs";
import { alert, company, draft, expect, fits, kept, test } from "./base";
import { SHELL_NAV } from "../../components/AppShell";

/* What surrounds every page: the way from one to the other, what is shown when a page breaks, and the draft as a file. */

for (const [name, width] of [["computer", 1280], ["tablet", 820], ["phone", 390]] as const)
  test(`every page can be reached and is named, on a ${name}`, async ({ page, open }) => {
    await page.setViewportSize({ width, height: 800 });
    await open("/ask");
    const nav = page.getByRole("navigation", { name: "Sections" });
    for (const { label, href } of SHELL_NAV) {
      const link = nav.getByRole("link", { name: label, exact: true });
      await expect(link.getByText(label)).toBeVisible();                                    // a sign alone has to be guessed
      await link.click();
      await expect(page).toHaveURL(new RegExp(`${href}(\\?|#|$)`));
      await expect(link).toHaveAttribute("aria-current", "page");
      await expect(link).toBeInViewport({ ratio: 0.9 });                                    // on a phone the row is moved to it
      await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
      await fits(page);
    }
  });

test("a page that breaks says so, keeps the draft, and there is a way out", async ({ page, open, expectFailure, allowComplaint }) => {
  allowComplaint(/Minified React error #31|error on the page/);
  expectFailure("422 /api/");
  await open("/studio", { issuer: { identity: { legalName: { no: "name" } }, offer: { platform: "BSE_SME", mechanism: "BOOK_BUILT" } } });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("This page stopped working");
  await expect(page.getByRole("button", { name: "Load the page again" })).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Save a copy" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^Draft-\d{4}-\d\d-\d\d\.ipo\.json$/);
  expect(JSON.parse(readFileSync(await file.path(), "utf8")).issuer.identity.legalName).toEqual({ no: "name" });
  await page.getByRole("button", { name: "Start an empty form" }).click();
  await page.getByRole("button", { name: "Replace my draft" }).click();
  await expect(page.getByRole("heading", { name: "Your company and the issue" })).toBeVisible();
});

test("an address that leads nowhere says so", async ({ page, open, expectFailure }) => {
  expectFailure("404 /no-such-page");
  await open("/no-such-page");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("There is no page at this address");
  await page.getByRole("link", { name: "Go to the overview" }).click();
  await expect(page).toHaveURL(/dashboard/);
});

test("a draft goes to another computer as a file, whole", async ({ page, open, browser }, info) => {
  await open("/studio", { issuer: company("demo-norspin"), step: 1 });
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Save a copy" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^Norspin-International-Limited-\d{4}-\d\d-\d\d\.ipo\.json$/);
  const saved = info.outputPath("saved.ipo.json");
  await file.saveAs(saved);

  const other = await (await browser.newContext()).newPage();
  await other.goto(new URL("/studio", page.url()).href);
  await other.getByLabel("Open a saved copy").setInputFiles(saved);
  await expect(other.locator("ol.steps [aria-current=step]")).toContainText("Worklist");      // where it was left
  expect((await draft(other)).issuer).toEqual((await draft(page)).issuer);
  await other.context().close();
});

test("opening a copy asks before it replaces a draft, and refuses what is none", async ({ page, open, expectFailure }, info) => {
  await open("/studio", { issuer: company("demo-norspin") });
  const put = async (name: string, content: string) => { const at = info.outputPath(name); writeFileSync(at, content); await page.getByLabel("Open a saved copy").setInputFiles(at); };
  const meridian = JSON.stringify({ issuer: company("demo-meridian"), step: 0 });

  await put("meridian.ipo.json", meridian);
  await expect(page.getByText("meridian.ipo.json takes the place of your draft of Norspin International Limited")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await kept(page, (d) => d.identity.legalName, "Norspin International Limited");

  for (const [content, says] of [["{}", "This is not a saved draft"], ["hello", "This is not a saved draft"]]) {
    await put("other.json", content);
    await page.getByRole("button", { name: "Replace my draft" }).click();
    await expect(alert(page).filter({ hasText: "The file was not opened" })).toContainText(says);
  }
  expectFailure("422 /api/validate");
  const broken = JSON.parse(meridian);
  broken.issuer.offer.faceValue = "ten";
  await put("changed-by-hand.json", JSON.stringify(broken));
  await page.getByRole("button", { name: "Replace my draft" }).click();
  await expect(alert(page).filter({ hasText: "The file was not opened" })).toContainText(/face value|faceValue/i);
  await kept(page, (d) => d.identity.legalName, "Norspin International Limited");

  await put("meridian.ipo.json", meridian);
  await page.getByRole("button", { name: "Replace my draft" }).click();
  await kept(page, (d) => d.identity.legalName, company("demo-meridian").identity.legalName);
});

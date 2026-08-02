// Headless click-through of the full IPO Setu wizard — verifies every step renders
// and no client-side runtime errors occur. Run: node e2e.js  (backend + dev server up).
const { chromium } = require("playwright");
// the wizard now lives at /studio; / is the landing page
const BASE = process.env.APP_URL || "http://localhost:3471/studio";
const OUT = process.env.OUT || "e2e-shots";
const fs = require("fs");
fs.mkdirSync(OUT, { recursive: true });

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 1400 } });
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  const shot = (n) => page.screenshot({ path: `${OUT}/${n}.png` });
  const step = async (label, fn) => { await fn(); console.log("  ✓ " + label); };

  await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: 180000 });
  await page.getByText("IPO Setu").first().waitFor({ timeout: 120000 });

  await step("1 Issuer — load demo", async () => {
    await page.getByRole("button", { name: /Load demo issuer/ }).click();
    await page.locator("input").first().waitFor({ timeout: 60000 });
    await shot("1_issuer");
    await page.getByRole("button", { name: /^Continue/ }).click();
  });

  await step("2 Worklist — tasks grouped by owner", async () => {
    await page.getByText("STILL TO DO").waitFor({ timeout: 60000 });
    await page.waitForTimeout(1200);
    await shot("2_worklist");
    await page.getByRole("button", { name: /^Continue/ }).click();
  });

  await step("3 Financials — skip", async () => {
    await page.locator("textarea").waitFor({ timeout: 60000 });
    await shot("3_financials");
    await page.getByRole("button", { name: /Skip/ }).click();
  });

  await step("4 Documents — evidence register", async () => {
    await page.getByText("EVIDENCE COVERAGE").waitFor({ timeout: 60000 });
    await page.waitForTimeout(1200);
    await shot("4_documents");
    await page.getByRole("button", { name: /Continue to diligence/ }).click();
  });

  await step("5 Diligence — verdict rendered", async () => {
    await page.locator(".verdict").waitFor({ timeout: 60000 });
    await shot("5_diligence");
    await page.getByRole("button", { name: /Continue to generate/ }).click();
  });

  await step("6 AI Draft — audit clean", async () => {
    await page.getByRole("button", { name: /^Draft with AI/ }).click();
    await page.locator(".auditbar").first().waitFor({ timeout: 60000 });
    await page.locator(".src").first().click(); // reveal provenance
    await shot("6_ai_clean");
  });

  await step("6b Adversarial — hallucination flagged", async () => {
    await page.getByRole("button", { name: /Adversarial/ }).click();
    await page.locator(".unsrc").first().waitFor({ timeout: 60000 });
    await shot("6b_adversarial");
    await page.getByRole("button", { name: /Continue to generate/ }).click();
  });

  await step("7 Generate — both document cards", async () => {
    await page.locator(".doccard").first().waitFor({ timeout: 60000 });
    await shot("7_generate");
  });

  await step("8 Review — workspace renders", async () => {
    await page.locator(".step", { hasText: "Review" }).click();
    await page.locator(".gatebar").waitFor({ timeout: 90000 });
    await page.locator(".secrow").first().waitFor({ timeout: 30000 });
    await shot("8_review");
  });

  await step("8b Review — approve + checklist round-trip", async () => {
    await page.locator(".secmain").first().click();
    await page.getByRole("button", { name: /^Approve/ }).first().click();
    // controlled checkbox: click, then confirm the backend round-trip updated the tile to 1/12
    await page.locator(".ddrow input").first().click();
    await page.getByText(/1\/12/).first().waitFor({ timeout: 20000 });
    await shot("8b_review_action");
  });

  await browser.close();
  if (errors.length) {
    console.log("\nCONSOLE / PAGE ERRORS:");
    errors.forEach((e) => console.log("  ✗ " + e));
    process.exit(2);
  }
  console.log("\nE2E OK — all 8 steps rendered, no console/page errors");
})().catch((e) => { console.error("\nE2E FAILED:", e.message); process.exit(1); });

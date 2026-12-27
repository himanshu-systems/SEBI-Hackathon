import { expect, Locator, Page, test as plain } from "@playwright/test";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { API } from "../where";

/* What all tests of the screens share: every one of them fails when the browser complains about anything, whatever
   else it looks at. */

export const DATA = join(__dirname, "../../../backend/data");
/** Six small papers of the sample company. */
export const PAPERS = join(__dirname, "../../../../norspin-drhp-test/uploads");
export const company = (name: "demo-norspin" | "demo-meridian" | "pragyawan") => JSON.parse(readFileSync(join(DATA, `${name}.json`), "utf8"));

interface Begin {
  issuer?: any; step?: number; dark?: boolean;
  /** Leaves the explanations open that a first visit shows. */
  first?: boolean;
  /** A workspace on the server, see `filed`. */
  key?: string;
}
interface Tools {
  /** Opens a page of the site, with a company in the draft if one is given. */
  open: (path: string, begin?: Begin) => Promise<void>;
  /** This test provokes such an answer on purpose, given as "422 /api/validate". */
  expectFailure: (what: string) => void;
  /** This test makes the browser complain on purpose. */
  allowComplaint: (what: RegExp) => void;
  quiet: void;
}

/** Said by the browser, but nothing of ours: answers that are errors are looked at below, and the framework fetches the
 *  styles of pages that are one click away before anybody clicks. */
const NOT_OURS = /Failed to load resource|was preloaded using link preload but not used/;

export const test = plain.extend<Tools & { allowed: string[]; fine: RegExp[] }>({
  allowed: async ({}, use) => { await use([]); },
  fine: async ({}, use) => { await use([]); },
  allowComplaint: async ({ fine }, use) => { await use((what) => { fine.push(what); }); },
  expectFailure: async ({ allowed }, use) => { await use((what) => { allowed.push(what); }); },
  open: async ({ page }, use) => {
    await use(async (path, { issuer, step = 0, dark = false, first = false, key = "" } = {}) => {
      await page.addInitScript(({ issuer, step, dark, first, key }) => {
        if (sessionStorage.getItem("test-begun")) return;             // only before the first page: later ones keep what was done
        sessionStorage.setItem("test-begun", "1");
        localStorage.setItem("ipo-theme", dark ? "dark" : "light");
        if (key) localStorage.setItem("ipo-setu-workspace", key);
        if (issuer) localStorage.setItem("ipo-studio-draft", JSON.stringify({ issuer, step, done: [] }));
        if (!first) for (const id of [...Array.from({ length: 8 }, (_, i) => `studio-step-${i}`), "documents-intro", "dash-intro", "findings-intro", "preview-intro", "assets-intro", "law"]) localStorage.setItem(`ipo-seen-${id}`, "1");
      }, { issuer, step, dark, first, key });
      await page.goto(path);
    });
  },
  quiet: [async ({ page, allowed, fine }, use) => {
    const said: string[] = [], failed: string[] = [];
    page.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !NOT_OURS.test(m.text())) said.push(`${m.type()}: ${m.text()}`); });
    page.on("pageerror", (e) => said.push(`error on the page: ${e.message}`));
    page.on("response", (r) => { if (r.status() >= 400) failed.push(`${r.status()} ${new URL(r.url()).pathname}`); });
    await use();
    expect(said.filter((s) => !fine.some((f) => f.test(s))), "what the browser complained about").toEqual([]);
    expect(failed.filter((f) => !allowed.some((a) => f.startsWith(a))), "answers that were errors").toEqual([]);
  }, { auto: true }],
});
export { API, expect };

/** The draft as this browser keeps it. */
export const draft = (page: Page): Promise<any> => page.evaluate(() => JSON.parse(localStorage.getItem("ipo-studio-draft") || "{}"));
/** Waits until something in the company's data is what it should be: what is typed is written after a short pause. */
export async function kept(page: Page, pick: (issuer: any) => unknown, want: unknown): Promise<void> {
  await expect.poll(async () => pick((await draft(page)).issuer)).toEqual(want);
}
/** Nothing sticks out at the side. */
export async function fits(page: Page): Promise<void> {
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "the page scrolls sideways").toBeLessThanOrEqual(0);
}
/** What a field says when something typed into it cannot be right. (The framework keeps an empty alert of its own on every page.) */
export const alert = (page: Page) => page.locator("[role=alert]:not(#__next-route-announcer__)");
export const step = (page: Page, name: string) => page.locator("ol.steps").getByRole("button", { name: new RegExp(`${name}( \\(done\\))?$`) }).click();
/** One of the parts of the company form. */
export async function section(page: Page, name: string): Promise<Locator> {
  const head = page.locator(".st-sections").getByRole("button", { name, exact: false }).first();
  if ((await head.getAttribute("aria-expanded")) === "false") await head.click();
  return page.locator(".st-sections .fold-body");
}

/** A workspace on the server with some of the sample papers in it, read to the end. Gives back its key. */
export async function filed(...names: string[]): Promise<string> {
  const ask = async (path: string, init: RequestInit = {}) => {
    const r = await fetch(API + path, init);
    if (!r.ok) throw new Error(`${r.status} ${path}: ${await r.text()}`);
    return r.json();
  };
  const { key } = await ask("/api/workspace", { method: "POST" }), headers = { "X-Workspace": key };
  for (const name of names) await ask(`/api/documents?name=${encodeURIComponent(name)}`, { method: "POST", headers, body: readFileSync(join(PAPERS, name)) });
  await expect.poll(async () => (await ask("/api/documents", { headers })).documents.map((d: any) => d.state).filter((s: string) => s !== "ready"), { timeout: 45_000 }).toEqual([]);
  return key;
}

/* The texts of the document: drafting them takes minutes when a real AI writes, so it goes on when the step is left,
   and the result is there when somebody comes back. */
import { useSyncExternalStore } from "react";
import { AiStatus, api, NarrativeResult } from "./api";
import { changeDraft, fingerprint, whichCompany } from "./draft";
import { said } from "./http";

/** The texts of the document that can be drafted, and where each stands in the data once a person has accepted it. */
export const TEXTS = [
  { section: "business-overview", key: "businessOverview", title: "Summary of our business" },
  { section: "risk-factors", key: "riskFactors", title: "Risk factors" },
  { section: "industry-overview", key: "industryOverview", title: "Industry overview" },
] as const;
export const accepted = (issuer: any, key: string): boolean => !!issuer?.narrative?.[key]?.paragraphs?.length;

interface Drafting {
  running: "draft" | "test" | null;
  problem: string;
  /** A draft with false sentences put in on purpose. It is shown and never kept. */
  test: NarrativeResult | null;
}
let now: Drafting = { running: null, problem: "", test: null };
const NONE: Drafting = now;
const watchers = new Set<() => void>();
const put = (part: Partial<Drafting>) => { now = { ...now, ...part }; watchers.forEach((w) => w()); };

export const useDrafting = (): Drafting =>
  useSyncExternalStore((w) => { watchers.add(w); return () => { watchers.delete(w); }; }, () => now, () => NONE);
export const closeTest = () => put({ test: null });

export async function draftTexts(issuer: any, test: boolean): Promise<void> {
  if (now.running) return;
  const company = whichCompany(), from = fingerprint(issuer);
  put({ running: test ? "test" : "draft", problem: "", test: null });
  try {
    const result = await api.narrativeDraft(issuer, test);
    if (company !== whichCompany()) return;               // about a company that is no longer open here
    if (test) put({ test: result }); else changeDraft({ narrative: { from, result, at: new Date().toISOString() } });
  } catch (e) { if (company === whichCompany()) put({ problem: said(e) }); }
  finally { put({ running: null }); }
}

/** Who wrote it, in words that go into the record. */
export const writer = (by: AiStatus | undefined): string =>
  by?.live ? `${by.provider}, ${by.model}` : by?.provider === "written by hand" ? "written by hand" : "the program’s own wording, without an AI";

const NAME = "ipo-my-name";
export const myName = (): string => { try { return localStorage.getItem(NAME) ?? ""; } catch { return ""; } };
export const keepMyName = (name: string): void => { try { localStorage.setItem(NAME, name); } catch { /* asked again next time */ } };

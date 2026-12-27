// The draft this browser is working on: the company's data, and what was made from it. There is one copy for all
// pages, so what is changed on one is there on the next, and in every other tab.
import { useEffect, useSyncExternalStore } from "react";
import { api } from "./api";
import type { NarrativeResult } from "./api";
import { Origin, valueAt } from "./paths";
import { persistKV, removeKV, restoreKV } from "./storage";

export const DRAFT_KEY = "ipo-studio-draft";
/** File names attached to picture slots (app/assets). They belong to one company, like the draft. */
export const ASSETS_ATTACHED_KEY = "ipo-studio-assets-attached";

/** Something that takes a while to make, with the data it was made from (see `fingerprint`), so that an outdated
 *  one says so. */
export interface Made<T> { from: string; result: T; at: string }
export interface Draft {
  issuer?: any;
  step?: number;
  /** The steps the user has gone on from. */
  done?: number[];
  narrative?: Made<NarrativeResult>;
  /** Texts somebody is still writing, by section. */
  writing?: Record<string, Paragraph[]>;
}
export interface Paragraph { topic: string; text: string }

/** What a stored or saved text says, without the parts that cannot be used. */
export const draftOf = (text: string | null): Draft => {
  try {
    const d = JSON.parse(text || "{}");
    if (!d || typeof d !== "object" || Array.isArray(d)) return {};
    // Earlier versions kept results without what they were made from; those are made again instead.
    return {
      ...(d.issuer && typeof d.issuer === "object" ? { issuer: d.issuer } : {}),
      ...(Number.isInteger(d.step) ? { step: d.step } : {}),
      ...(Array.isArray(d.done) ? { done: d.done.filter(Number.isInteger) } : {}),
      ...(d.narrative?.from && Array.isArray(d.narrative.result?.sections) ? { narrative: d.narrative } : {}),
      ...(d.writing && typeof d.writing === "object" ? { writing: d.writing } : {}),
    };
  } catch { return {}; }
};

let now: Draft | null = null;                         // null until this browser's storage has been read
let reading: Promise<Draft> | undefined;
const watchers = new Set<() => void>();
const put = (next: Draft) => { now = next; watchers.forEach((w) => w()); };

export const readDraft = (): Promise<Draft> =>
  now ? Promise.resolve(now) : (reading ??= restoreKV(DRAFT_KEY).then((t) => { if (!now) put(draftOf(t)); return now!; }));

const watch = (w: () => void) => { watchers.add(w); return () => { watchers.delete(w); }; };
/** The draft, and null as long as the browser has not been asked for it. */
export function useDraft(): Draft | null {
  useEffect(() => { void readDraft(); }, []);
  return useSyncExternalStore(watch, () => now, () => null);
}
/** Something from the company's data. Whoever uses this is drawn again only when it changes, so typing into one of
 *  a thousand fields stays quick. `pick` must give back the same thing for the same data, not a new object each time. */
export const useIssuer = <T,>(pick: (issuer: any) => T): T => useSyncExternalStore(watch, () => pick(now?.issuer), () => pick(undefined));
export const useValue = (path: string): any => useIssuer((d) => valueAt(d, path));
/** The note on exactly this place: a file, or a person. */
export const useNote = (path: string): Origin | undefined => useIssuer((d) => d?.meta?.fieldProvenance?.[path]);

/** Change part of the draft and leave the rest as it is, whichever page wrote it. */
export function changeDraft(part: Partial<Draft>): void {
  const change = (d: Draft) => {
    const next = { ...d, ...part };
    for (const k of Object.keys(next) as (keyof Draft)[]) if (next[k] === undefined) delete next[k];
    persistKV(DRAFT_KEY, JSON.stringify(next));
    put(next);
  };
  if (now) change(now); else void readDraft().then(change);
}

/** Change the company's data, starting from what it is at this moment: two fields may be finished at the same time. */
export function changeIssuer(edit: (issuer: any) => any): void {
  if (!now?.issuer) return;
  const issuer = edit(now.issuer);
  if (issuer !== now.issuer) changeDraft({ issuer });
}

let companies = 0;
/** Changes when another company is opened, so that a slow answer about the last one is not kept for this one. */
export const whichCompany = (): number => companies;

/** Another company: nothing made for the last one may stay. `rest` is what was saved with this one. */
export function startDraft(issuer: any, rest: Partial<Draft> = {}): void {
  companies++;
  const next: Draft = { step: 0, done: [], ...rest, issuer };
  persistKV(DRAFT_KEY, JSON.stringify(next));
  removeKV(ASSETS_ATTACHED_KEY);
  put(next);
}

// Another tab changed the draft. Without this, the next edit here would write the older data over it.
if (typeof window !== "undefined") window.addEventListener("storage", (e) => {
  if (e.key !== DRAFT_KEY && e.key !== null) return;
  // Nothing in it: it was too large for this storage, and the larger one takes a moment longer.
  if (e.newValue) put(draftOf(e.newValue));
  else setTimeout(() => void restoreKV(DRAFT_KEY).then((t) => put(draftOf(t))), 400);
});

/** The company being worked on, or the sample company when there is none yet. Every page outside the studio loads
 *  through this; `fromDraft` says which of the two it got. */
export async function loadIssuer(): Promise<{ issuer: any; fromDraft: boolean }> {
  const { issuer } = await readDraft();
  return issuer ? { issuer, fromDraft: true } : { issuer: await api.demo(), fromDraft: false };
}

/** A short name for this exact data. Two drafts with one name are the same draft for our purpose: telling a result
 *  made from today's data from one made before an edit. */
export function fingerprint(data: unknown): string {
  const text = JSON.stringify(data) ?? "";
  let a = 0x811c9dc5, b = 0x1b873593;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    a = Math.imul(a ^ c, 0x01000193);
    b = Math.imul(b ^ c, 0x85ebca6b) ^ (b >>> 13);
  }
  return `${text.length.toString(36)}-${(a >>> 0).toString(36)}-${(b >>> 0).toString(36)}`;
}

export const isEmptyCompany = (issuer: any): boolean =>
  !issuer?.identity?.legalName && !issuer?.identity?.cin && !(issuer?.financials?.periods ?? []).some((p: any) => p?.revenueFromOperationsMn != null);

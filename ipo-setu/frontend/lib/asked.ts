// The questions asked before, kept in this browser and nowhere else.
import { useEffect, useSyncExternalStore } from "react";
import type { Where } from "./ask";
import { persistKV, removeKV, restoreKV } from "./storage";

export interface Asked { question: string; where: Where; language: string }
const KEY = "ipo-asked", MOST = 20;
const NONE: Asked[] = [];
let list: Asked[] = NONE, read: Promise<void> | null = null;
const watching = new Set<() => void>();
const put = (next: Asked[]) => { list = next; for (const tell of watching) tell(); };

const load = () => (read ??= restoreKV(KEY).then((got) => {
  try { const all = JSON.parse(got ?? "[]"); if (Array.isArray(all)) put(all.filter((a) => typeof a?.question === "string").slice(0, MOST)); } catch {}
}));

export function useAsked(): Asked[] {
  useEffect(() => { void load(); }, []);
  return useSyncExternalStore((tell) => { watching.add(tell); return () => { watching.delete(tell); }; }, () => list, () => NONE);
}
/** The newest stands first, and each question once. */
export async function remember(one: Asked): Promise<void> {
  await load();
  put([one, ...list.filter((a) => a.question !== one.question)].slice(0, MOST));
  persistKV(KEY, JSON.stringify(list));
}
export function forgetAsked(): void {
  put(NONE);
  removeKV(KEY);
}

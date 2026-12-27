// What stands behind the # in the address. It is never sent to a web server, and the Back button works with it.
import { useSyncExternalStore } from "react";

const watching = new Set<() => void>();
function watch(tell: () => void) {
  watching.add(tell);
  window.addEventListener("popstate", tell);
  window.addEventListener("hashchange", tell);
  return () => { watching.delete(tell); window.removeEventListener("popstate", tell); window.removeEventListener("hashchange", tell); };
}
export const useHash = (): string => useSyncExternalStore(watch, () => window.location.hash, () => "");

/** Goes to another address of the same page. */
export function goTo(address: string): void {
  if (address !== window.location.pathname + window.location.search + window.location.hash) window.history.pushState(null, "", address);
  for (const tell of watching) tell();
}

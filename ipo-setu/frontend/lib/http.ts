// Talking to the server: its address, its errors in words, and the key to this browser's files.
import { humanisePath } from "./humanise";
import { persistKV, removeKV, restoreKV } from "./storage";

// 127.0.0.1, not localhost: localhost resolves to ::1 first on Windows and uvicorn binds IPv4, so every call pays a ~2s IPv6 connect timeout first.
export const BASE = process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8471";

export class ApiError extends Error {
  constructor(message: string, public statusCode?: number, public detail?: any) {
    super(message);
    this.name = "ApiError";
  }
}

/** Any thrown thing as a sentence to show. */
export const said = (e: unknown): string => (e instanceof Error && e.message) || String(e || "Something went wrong. Try again.");

const UNREACHABLE = "The server cannot be reached. It may be starting or offline. Try again in a moment.";
const OFFLINE = "You are offline. Check your internet connection and try again.";
const unreachable = () => new ApiError(typeof navigator !== "undefined" && !navigator.onLine ? OFFLINE : UNREACHABLE);

/** The server's own words where it sent some. A page from a proxy in between is not shown. */
export function failure(status: number, body: string): ApiError {
  let detail: any;
  try { const parsed = JSON.parse(body); detail = parsed?.detail ?? parsed; } catch {}
  if (typeof detail === "string" && detail) return new ApiError(detail, status, detail);
  if (typeof detail?.message === "string") return new ApiError(detail.message, status, detail);
  if (typeof detail?.schemaError === "string") {
    const where = Array.isArray(detail.path) && detail.path.length ? humanisePath(dotted(detail.path)) : "";
    return new ApiError(where ? `${where}: ${detail.schemaError}` : detail.schemaError, status, detail);
  }
  if (Array.isArray(detail) && detail[0]?.msg) {
    const what = detail.map((d: any) => [d.loc?.slice(1).join(" "), d.msg].filter(Boolean).join(": "));
    return new ApiError(what.join("; "), status, detail);
  }
  return new ApiError(
    status === 429 ? "Too many requests at once. Wait a moment and try again."
      : status === 413 ? "That is larger than the server accepts."
      : status >= 502 && status <= 504 ? "The server is busy or restarting. Try again in a few moments."
      : "Something went wrong on the server. Try again.", status, detail);
}

const dotted = (path: (string | number)[]) =>
  path.reduce<string>((s, p) => (typeof p === "number" ? `${s}[${p}]` : s ? `${s}.${p}` : p), "");

export interface Options {
  method?: string;
  /** Sent as JSON. */
  json?: unknown;
  signal?: AbortSignal;
  /** Give up after this long. A server that hangs must not leave a spinner turning forever. */
  timeoutMs?: number;
  headers?: Record<string, string>;
}

export async function call<T>(path: string, opts: Options = {}, read: (r: Response) => Promise<T> = (r) => r.json()): Promise<T> {
  const stop = new AbortController();
  let late = false;
  const timer = setTimeout(() => { late = true; stop.abort(); }, opts.timeoutMs ?? 60_000);
  const cancel = () => stop.abort();
  if (opts.signal?.aborted) cancel();
  opts.signal?.addEventListener("abort", cancel, { once: true });
  try {
    const r = await fetch(BASE + path, {
      method: opts.method ?? (opts.json === undefined ? "GET" : "POST"),
      headers: { ...(opts.json === undefined ? {} : { "Content-Type": "application/json" }), ...opts.headers },
      body: opts.json === undefined ? undefined : JSON.stringify(opts.json),
      signal: stop.signal,
    });
    if (!r.ok) throw failure(r.status, await r.text());
    return await read(r);
  } catch (e) {
    if (e instanceof ApiError || opts.signal?.aborted) throw e;
    if (late) throw new ApiError("The server took too long to answer. Try again.");
    throw unreachable();
  } finally {
    clearTimeout(timer);
    opts.signal?.removeEventListener("abort", cancel);
  }
}

/* ------------------------------------------------------------------ workspace
   The server keeps a company's files and its review behind a key that only this
   browser holds. It is made the first time something private is stored. */

const WORKSPACE = "ipo-setu-workspace";
const LOST = "ipo-setu-workspace-lost";
let making: Promise<string> | null = null;

/** The key, or "" when nothing has been stored yet and `make` is false. */
export async function workspaceKey(make = true): Promise<string> {
  const key = await restoreKV(WORKSPACE);
  if (key || !make) return key || "";
  const open = async () => {
    const other = await restoreKV(WORKSPACE);             // made by another tab meanwhile
    if (other) return other;
    const made = await call<{ key: string }>("/api/workspace", { method: "POST" });
    persistKV(WORKSPACE, made.key);
    return made.key;
  };
  making ??= (typeof navigator !== "undefined" && navigator.locks ? navigator.locks.request(WORKSPACE, open) as Promise<string> : open())
    .finally(() => { making = null; });
  return making;
}

/** Whether the server has forgotten this browser's files. Shown once, until dismissed. */
export const filesWereLost = async () => (await restoreKV(LOST)) === "1";
export const noteLossSeen = () => removeKV(LOST);

async function forget(key: string): Promise<void> {
  if ((await restoreKV(WORKSPACE)) !== key) return;       // already replaced
  removeKV(WORKSPACE);
  persistKV(LOST, "1");
}

/** Run something that needs the key. The server may no longer know it: files are erased after a year
 *  without a visit, and a server that was set up anew has none. Then a new workspace is opened. */
export async function withKey<T>(run: (headers: Record<string, string>) => Promise<T>): Promise<T> {
  const key = await workspaceKey();
  try {
    return await run({ "X-Workspace": key });
  } catch (e) {
    if (!(e instanceof ApiError && e.statusCode === 401)) throw e;
    await forget(key);
    return run({ "X-Workspace": await workspaceKey() });
  }
}

/** A call about this company's own files or review. */
export const mine = <T>(path: string, opts: Options = {}, read?: (r: Response) => Promise<T>): Promise<T> =>
  withKey((headers) => call<T>(path, { ...opts, headers: { ...opts.headers, ...headers } }, read));

/** A call that also works without a workspace, and does not open one. */
export async function perhapsMine<T>(path: string, opts: Options = {}): Promise<T> {
  return (await workspaceKey(false)) ? mine<T>(path, opts) : call<T>(path, opts);
}

/** Erase everything the server keeps for this browser. */
export async function eraseWorkspace(): Promise<void> {
  const key = await workspaceKey(false);
  if (key) await mine("/api/workspace", { method: "DELETE" });
  removeKV(WORKSPACE);
  removeKV(LOST);
}

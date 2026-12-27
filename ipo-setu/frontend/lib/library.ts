// The company's own files on the server: sending them, what was read from them, and what they say about the draft.
import { useSyncExternalStore } from "react";
import { ApiError, BASE, call, failure, mine, said, withKey, workspaceKey } from "./http";

/* ---------------------------------------------------------------------- types */

export type DocState = "queued" | "reading" | "indexing" | "ready" | "failed";
export interface Doc {
  id: string; name: string; kind: string | null; category: string; bytes: number;
  state: DocState; error: string | null;
  pages: number | null; read: number; passages: number; vectors: number;
  created: number; finished: number | null;
  methods: Record<string, number>; languages: string[];
  problems: { page: number; label: string; problem: string; unread: boolean }[];
  /** Pages with something on them that nobody could read. */
  unread: number; coverage: number;
  /** How many facts were found, by kind. Null until they have been looked for. Only in the list of all files. */
  facts?: Partial<Record<FactKind, number>> | null;
}
/** Nothing more will happen to this file by itself. */
export const isDone = (d: Doc) => d.state === "failed" || (d.state === "ready" && d.facts !== null);
/** Its values can be compared and used. */
export const hasFacts = (d: Doc) => d.state === "ready" && !!d.facts;

export interface LibraryStatus {
  meaning: { state: string; detail?: string };
  ocr: { available: boolean; languages: string[] };
  maxUploadMb: number; keptDays: number | null;
  /** Set when this server forgets files at the next restart. */
  warning: string | null;
}

export type FactKind = "financials" | "identity" | "capital" | "people" | "objects" | "legal";
export const FACT_KINDS: { kind: FactKind; label: string }[] = [
  { kind: "identity", label: "Company details" },
  { kind: "financials", label: "Restated financials" },
  { kind: "capital", label: "Capital structure" },
  { kind: "people", label: "Directors and key people" },
  { kind: "objects", label: "Objects of the issue" },
  { kind: "legal", label: "Litigation and approvals" },
];

export interface Place { doc: string; name: string; page: number; quote: string; shown: string }
export interface Fact {
  kind: FactKind; field: string; value: any; page: number; quote: string;
  /** As printed in the file, and the same in the words this program uses. */
  shown: string; said: string;
  label: string; when: string;
  period?: string; period_end?: string; months?: number; of?: string;
  how: "read" | "ai"; weight: number; unsure?: boolean; problem?: string;
}
export interface FactReport { kind: FactKind; group: string; checks: { check: string; ok: boolean; when: string; detail?: string }[]; facts: Fact[]; [k: string]: any }

export type RowStatus = "matches" | "differs" | "nosource" | "missing";
export interface CompareRow {
  id: string; kind: FactKind; field: string; period: string; when: string; path: string; label: string; status: RowStatus;
  draft?: string; found?: string; places?: Place[];
  /** Read by an AI, or unclear on the scan: a person decides, it is never taken over in bulk. */
  ai?: boolean; unsure?: boolean; problem?: string;
  others?: { found: string; places: Place[] }[];
  backedBy?: Place[]; parts?: { what: string; draft: string; found: string }[]; adds?: string[]; disputed?: boolean;
}
export interface Comparison { rows: CompareRow[]; counts: Record<RowStatus | "disputed", number> }

/** A value nobody needs to look at twice: read by rule, clear on the page, and no file says otherwise. */
export const isClear = (r: CompareRow) => !r.ai && !r.unsure && !r.disputed && !r.problem;

export interface PageText {
  number: number; label: string; method: string; language: string; confidence: number | null; problem: string | null;
  blocks: { kind: string; text: string; bold: boolean }[];
}

/* ---------------------------------------------------------------------- calls */

const file = (doc: string) => `/api/documents/${encodeURIComponent(doc)}`;

export const library = {
  status: () => call<LibraryStatus>("/api/library/status"),
  /** Without a workspace there are no files, and asking must not open one. */
  documents: async (): Promise<Doc[]> =>
    (await workspaceKey(false)) ? (await mine<{ documents: Doc[] }>("/api/documents")).documents : [],
  about: (doc: string, signal?: AbortSignal) => mine<Doc>(file(doc), { signal }),
  remove: (doc: string) => mine(file(doc), { method: "DELETE" }),
  page: (doc: string, n: number, signal?: AbortSignal) => mine<PageText>(`${file(doc)}/pages/${n}`, { signal }),
  /** The page as a picture with the quoted words marked, and how far down the first mark is (0 to 1), or null
   *  when the words were not found on it. */
  picture: (doc: string, n: number, quote = "", scale = 1.6, signal?: AbortSignal) =>
    mine<{ picture: Blob; mark: number | null }>(
      `${file(doc)}/pages/${n}/image?${new URLSearchParams({ quote: quote.slice(0, 1400), scale: String(scale) })}`, { signal },
      async (r) => ({ mark: r.headers.get("X-Marked") === "1" ? Number(r.headers.get("X-Mark-At")) || 0 : null, picture: await r.blob() })),
  original: (doc: string) => mine<Blob>(`${file(doc)}/file`, { timeoutMs: 600_000 }, (r) => r.blob()),
  facts: (doc: string, signal?: AbortSignal) =>
    mine<{ document: string; problem: string; kinds: Record<FactKind, FactReport> }>(`${file(doc)}/facts`, { signal, timeoutMs: 180_000 }),
  /** Ask the AI for what the rules did not find. Every value is checked against the page before it is kept. */
  factsByAi: (doc: string, kinds: FactKind[]) =>
    mine<{ document: string; kinds: Partial<Record<FactKind, FactReport>>; account: Record<string, { asked: string[]; found: number; dropped: string[]; problem: string }> }>(
      `${file(doc)}/facts/ai`, { json: { kinds }, timeoutMs: 600_000 }),
  compare: async (issuer: any, docs?: string[]): Promise<Comparison> =>
    (await workspaceKey(false))
      ? mine<Comparison>("/api/facts/compare", { json: { issuer, docs }, timeoutMs: 180_000 })
      : { rows: [], counts: { matches: 0, differs: 0, nosource: 0, missing: 0, disputed: 0 } },
  /** The draft with these values taken over, each with the page it came from. Nothing is stored on the server. */
  use: (issuer: any, ids: string[], choice?: Record<string, number>, docs?: string[]) =>
    mine<{ issuer: any; changed: { id: string; path: string; label: string; value: string }[] }>(
      "/api/facts/use", { json: { issuer, ids, choice, docs }, timeoutMs: 180_000 }),
};

/* -------------------------------------------------------------------- uploads
   One file after the other, in pieces, so a dropped connection costs one piece
   and not the whole file. The queue lives outside the pages: uploads go on
   while the reader is somewhere else in the app. */

export interface Upload {
  id: number; name: string; size: number; sent: number;
  state: "waiting" | "sending" | "retrying" | "failed";
  error?: string;
}
const PIECE = 4 * 1024 * 1024;
const MOST_TRIES = 8;
const NONE: Upload[] = [];

let queue: Upload[] = NONE;
let running = false;
let counter = 0;
const files = new Map<number, { file: File; category: string; stop: AbortController }>();
const listeners = new Set<() => void>();
const arrivals = new Set<(doc: Doc, isNew: boolean) => void>();

function set(next: Upload[]) {
  queue = next;
  listeners.forEach((l) => l());
}
const patch = (id: number, p: Partial<Upload>) => set(queue.map((u) => (u.id === id ? { ...u, ...p } : u)));

export const useUploads = (): Upload[] =>
  useSyncExternalStore((l) => { listeners.add(l); return () => { listeners.delete(l); }; }, () => queue, () => NONE);

/** Called with each file once the server has all of it. Returns how to stop listening. */
export function onArrival(fn: (doc: Doc, isNew: boolean) => void): () => void {
  arrivals.add(fn);
  return () => { arrivals.delete(fn); };
}

export function addFiles(list: Iterable<File>, category = ""): void {
  const added: Upload[] = [];
  for (const f of list) {
    const id = ++counter;
    files.set(id, { file: f, category, stop: new AbortController() });
    added.push({ id, name: f.name, size: f.size, sent: 0, state: "waiting" });
  }
  if (!added.length) return;
  set([...queue, ...added]);
  void work();
}

export function cancelUpload(id: number): void {
  files.get(id)?.stop.abort();
  files.delete(id);
  set(queue.filter((u) => u.id !== id));
}

export function retryUpload(id: number): void {
  const it = files.get(id);
  if (!it) return;
  it.stop = new AbortController();
  patch(id, { state: "waiting", error: undefined });
  void work();
}

const keepOpen = (e: BeforeUnloadEvent) => { e.preventDefault(); };

async function work(): Promise<void> {
  if (running) return;
  running = true;
  window.addEventListener("beforeunload", keepOpen);
  try {
    for (let next; (next = queue.find((u) => u.state === "waiting")); ) {
      const { id } = next;
      const it = files.get(id);
      if (!it) { set(queue.filter((u) => u.id !== id)); continue; }
      patch(id, { state: "sending" });
      try {
        const got = await send(it.file, it.category, (p) => patch(id, p), it.stop.signal);
        files.delete(id);
        set(queue.filter((u) => u.id !== id));
        arrivals.forEach((fn) => fn(got.document, got.new));
      } catch (e) {
        if (!it.stop.signal.aborted) patch(id, { state: "failed", error: said(e) });
      }
    }
  } finally {
    running = false;
    window.removeEventListener("beforeunload", keepOpen);
  }
}

interface Arrived { document: Doc; new: boolean }

/** One request with a body, telling how much has left. fetch cannot say that. */
function put(method: string, path: string, body: Blob, headers: Record<string, string>, onSent: (n: number) => void, signal: AbortSignal): Promise<any> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(new ApiError("Cancelled."));
    const x = new XMLHttpRequest();
    const cancel = () => x.abort();
    const done = () => signal.removeEventListener("abort", cancel);
    x.open(method, BASE + path);
    for (const [k, v] of Object.entries(headers)) x.setRequestHeader(k, v);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    // The clock runs from the last sign of life, because a piece may take minutes on a slow line.
    let quiet = setTimeout(cancel, 120_000);
    const alive = () => { clearTimeout(quiet); quiet = setTimeout(cancel, 120_000); };
    x.upload.onprogress = (e) => { alive(); onSent(e.loaded); };
    x.upload.onload = alive;
    x.onloadend = () => {
      clearTimeout(quiet);
      done();
      if (!x.status) return reject(new ApiError(navigator.onLine ? "The connection to the server was lost." : "You are offline."));
      if (x.status >= 400) return reject(failure(x.status, x.responseText));
      try { resolve(JSON.parse(x.responseText)); } catch { reject(new ApiError("The server's answer could not be read.", x.status)); }
    };
    signal.addEventListener("abort", cancel, { once: true });
    x.send(body);
  });
}

const wait = (ms: number, signal: AbortSignal) => new Promise<void>((resolve) => {
  const t = setTimeout(resolve, ms);
  signal.addEventListener("abort", () => { clearTimeout(t); resolve(); }, { once: true });
});

async function send(f: File, category: string, tell: (p: Partial<Upload>) => void, signal: AbortSignal): Promise<Arrived> {
  const about = new URLSearchParams({ name: f.name.slice(-240), category });
  if (f.size <= PIECE)
    return patiently(tell, signal, () => withKey((h) => put("POST", `/api/documents?${about}`, f, h, (sent) => tell({ sent }), signal)));

  // The same file chosen again after the page was closed goes on where it stopped.
  const mark = `ipo-setu-upload:${f.name}:${f.size}:${f.lastModified}`;
  const unmark = () => { try { localStorage.removeItem(mark); } catch {} };
  const begin = async () => {
    const { id } = await mine<{ id: string }>(`/api/uploads?${new URLSearchParams({ ...Object.fromEntries(about), size: String(f.size) })}`, { method: "POST", signal });
    try { localStorage.setItem(mark, id); } catch {}
    return id;
  };
  const arrived = (id: string) => mine<{ have: number }>(`/api/uploads/${id}`, { signal }).then((r) => r.have);
  let id = "", have = 0;
  try {
    id = localStorage.getItem(mark) || "";
    if (id) have = await arrived(id);
  } catch { id = ""; have = 0; }
  try {
    for (;;) {
      const r: any = await patiently(tell, signal, async () => {
        if (!id) { have = 0; id = await begin(); }
        try {
          return await withKey((h) => put("PATCH", `/api/uploads/${id}?at=${have}`, f.slice(have, have + PIECE), h, (sent) => tell({ sent: Math.min(f.size, have + sent) }), signal));
        } catch (e) {
          if (e instanceof ApiError && e.statusCode === 404) id = "";               // expired: from the start
          else if (id) have = await arrived(id).catch(() => have);                  // part of the piece may have arrived
          throw e;
        }
      });
      if (r.document) { unmark(); return r; }
      have = r.have;
      tell({ sent: have });
    }
  } catch (e) {
    if (signal.aborted || !passes(e)) unmark();           // cancelled or refused; after a lost line, "Try again" goes on from here
    throw e;
  }
}

/** Whether the same request may work in a moment, as opposed to a refusal. */
function passes(e: unknown): boolean {
  const code = e instanceof ApiError ? e.statusCode : undefined;
  return code === undefined || code === 404 || code === 409 || code === 429 || (code >= 500 && code !== 507);
}

/** Try again after a lost connection or a busy server, waiting longer each time. Not after a refusal. */
async function patiently<T>(tell: (p: Partial<Upload>) => void, signal: AbortSignal, run: () => Promise<T>): Promise<T> {
  for (let tries = 1; ; tries++) {
    try {
      const got = await run();
      if (tries > 1) tell({ state: "sending", error: undefined });
      return got;
    } catch (e) {
      if (signal.aborted || !passes(e) || tries >= MOST_TRIES) throw e;
      tell({ state: "retrying", error: said(e) });
      await wait(Math.min(30_000, 1000 * 2 ** (tries - 1)), signal);
      if (signal.aborted) throw e;
    }
  }
}

/* ============================================================================
   Durable key/value persistence for work product: the studio draft (issuer +
   narrative + diligence caches), the documents page's extraction history, the
   assets page's attached filenames. All are expensive to recompute (the
   narrative alone is ~86s against a live model) and previously lived only in
   localStorage, written through a bare `try { localStorage.setItem(...) }
   catch {}` at every call site — quiet on success and quiet on failure alike.
   That fails silently past localStorage's ~5-10MB quota (setItem throws
   QuotaExceededError), and localStorage is also the storage most likely to be
   swept by "clear browsing data", Safari's 7-day inactive-site eviction, or a
   privacy-mode restriction that leaves it read-only.

   IndexedDB has a much larger quota (typically hundreds of MB+) and different
   eviction behaviour, so every write here goes to both: localStorage
   synchronously (today's fast path — many call sites read it back on the very
   next render) and IndexedDB asynchronously as a backstop. Restoring checks
   localStorage first and falls back to IndexedDB, repairing localStorage from
   it when that happens — so a wipe of one still recovers from the other.
   ========================================================================== */

const DB_NAME = "ipo-setu-store";
const STORE = "kv";

let dbPromise: Promise<IDBDatabase> | null = null;

function openDb(): Promise<IDBDatabase> {
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") { reject(new Error("indexedDB unavailable")); return; }
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => { req.result.createObjectStore(STORE); };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  return dbPromise;
}

async function idbSet(key: string, value: string): Promise<void> {
  try {
    const db = await openDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).put(value, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } catch { /* best-effort backstop — localStorage's own write already ran */ }
}

async function idbDelete(key: string): Promise<void> {
  try {
    const db = await openDb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).delete(key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } catch {}
}

async function idbGet(key: string): Promise<string | null> {
  try {
    const db = await openDb();
    return await new Promise<string | null>((resolve, reject) => {
      const tx = db.transaction(STORE, "readonly");
      const req = tx.objectStore(STORE).get(key);
      req.onsuccess = () => resolve(req.result ?? null);
      req.onerror = () => reject(req.error);
    });
  } catch { return null; }
}

/** What this tab last wrote, for the moment localStorage has no room for it. */
const kept = new Map<string, string>();

/** Write-through: localStorage now (sync), IndexedDB in the background. Fire-and-forget
 *  is intentional: callers that need the merge-then-write pattern read the fresh value
 *  back with peekKV, which this keeps current.
 *  When localStorage is full, the value it still holds is an older one. It is removed,
 *  because restoreKV would otherwise return it before the newer one in IndexedDB. */
export function persistKV(key: string, value: string): void {
  kept.set(key, value);
  try { localStorage.setItem(key, value); }
  catch { try { localStorage.removeItem(key); } catch {} }
  void idbSet(key, value);
}

export function removeKV(key: string): void {
  kept.delete(key);
  try { localStorage.removeItem(key); } catch {}
  void idbDelete(key);
}

/** The current value without waiting, for reading, changing and writing back in one go. */
export function peekKV(key: string): string | null {
  try {
    const v = localStorage.getItem(key);
    if (v != null) return v;
  } catch {}
  return kept.get(key) ?? null;
}

/** Read localStorage first; if it has nothing (evicted, cleared, no room on a prior
 *  write), fall back to IndexedDB and repair localStorage from what it finds. */
export async function restoreKV(key: string): Promise<string | null> {
  const now = peekKV(key);
  if (now != null) return now;
  const v = await idbGet(key);
  if (v != null) {
    kept.set(key, v);
    try { localStorage.setItem(key, v); } catch {}
  }
  return v;
}

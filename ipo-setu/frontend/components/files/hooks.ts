import { useCallback, useEffect, useRef, useState } from "react";
import { filesWereLost, noteLossSeen, said } from "@/lib/http";
import { Comparison, Doc, FactKind, LibraryStatus, hasFacts, isDone, library, onArrival } from "@/lib/library";

/** This company's files, kept up to date while any of them is still being read. */
export function useLibrary() {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [status, setStatus] = useState<LibraryStatus | null>(null);
  const [problem, setProblem] = useState("");
  const [lost, setLost] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const latest = useRef(0);

  const refresh = useCallback(async () => {
    clearTimeout(timer.current);
    const mine = ++latest.current;                  // a slower, older answer must not replace a newer one
    let again = 0;
    try {
      const list = await library.documents();
      if (mine !== latest.current) return;
      setDocs(list);
      setProblem("");
      if (list.some((d) => !isDone(d))) again = 1500;
    } catch (e) {
      if (mine !== latest.current) return;
      setProblem(said(e));
      again = 6000;
    }
    const gone = await filesWereLost();
    if (mine !== latest.current) return;
    setLost(gone);
    if (again) timer.current = setTimeout(refresh, again);
  }, []);

  useEffect(() => {
    void refresh();
    library.status().then(setStatus, () => {});
    const stop = onArrival(() => void refresh());
    return () => { stop(); latest.current++; clearTimeout(timer.current); };
  }, [refresh]);

  const remove = useCallback(async (id: string) => {
    await library.remove(id);
    setDocs((d) => d?.filter((x) => x.id !== id) ?? null);
    void refresh();
  }, [refresh]);

  return { docs, status, problem, lost, refresh, remove, lossSeen: () => { noteLossSeen(); setLost(false); } };
}

/** Changes when what the files say may have changed. */
export const filesKey = (docs: Doc[] | null) => (docs ?? []).filter(hasFacts).map((d) => `${d.id}:${d.finished}`).sort().join(" ");

/** What the files say about this draft. Asked again whenever the draft or the files change; until the new answer
 *  is there the old one stays, so nothing jumps. */
export function useComparison(issuer: any, files: string, kinds?: FactKind[]) {
  const [data, setData] = useState<Comparison | null>(null);
  const [other, setOther] = useState<{ draft: string; found: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState("");
  const [again, setAgain] = useState(0);
  const only = kinds?.join() ?? "";

  useEffect(() => {
    if (!issuer || !files) { setData(null); setOther(null); setLoading(false); setProblem(""); return; }
    let live = true;
    setLoading(true);
    library.compare(issuer).then((got) => {
      if (!live) return;
      setData(only ? restrict(got, only.split(",")) : got);
      const name = got.rows.find((r) => r.kind === "identity" && r.field === "legalName" && r.status === "differs");
      setOther(name ? { draft: String(name.draft), found: String(name.found) } : null);
      setProblem("");
    }, (e) => { if (live) setProblem(said(e)); }).finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [issuer, files, only, again]);

  /** Set when the files are about another company than the draft: then nothing should be taken over without thinking. */
  return { data, other, loading, problem, retry: () => setAgain((n) => n + 1) };
}

function restrict(all: Comparison, kinds: string[]): Comparison {
  const rows = all.rows.filter((r) => kinds.includes(r.kind));
  const n = (s: string) => rows.filter((r) => r.status === s).length;
  return { rows, counts: { matches: n("matches"), differs: n("differs"), nosource: n("nosource"), missing: n("missing"), disputed: rows.filter((r) => r.disputed).length } };
}

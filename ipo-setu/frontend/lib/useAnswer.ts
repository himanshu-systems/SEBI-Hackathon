import { useEffect, useRef, useState } from "react";
import { said } from "./http";

export interface Answer<T> { data: T | null; loading: boolean; problem: string; retry: () => void }

/** The server's answer about something, asked again whenever that changes. Until the new answer is there the old one
 *  stays, so nothing jumps. `wait` holds the question back while a person is still typing. Null asks nothing. */
export function useAnswer<A, T>(about: A | null | undefined, ask: (about: A) => Promise<T>, wait = 0): Answer<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(about != null);
  const [problem, setProblem] = useState("");
  const [again, setAgain] = useState(0);
  const latest = useRef(ask);
  const first = useRef(true);
  useEffect(() => { latest.current = ask; });

  useEffect(() => {
    if (about == null) { setData(null); setLoading(false); setProblem(""); first.current = true; return; }
    let live = true;
    setLoading(true);
    const t = setTimeout(() => {
      latest.current(about).then((got) => { if (live) { setData(got); setProblem(""); } }, (e) => { if (live) setProblem(said(e)); })
        .finally(() => { if (live) setLoading(false); });
    }, first.current ? 0 : wait);
    first.current = false;
    return () => { live = false; clearTimeout(t); };
  }, [about, wait, again]);

  return { data, loading, problem, retry: () => { first.current = true; setAgain((n) => n + 1); } };
}

import { useEffect, useRef, useState } from "react";
import { Answer, ask, Where } from "@/lib/ask";
import { said } from "@/lib/http";

export interface About { question: string; where: Where }
/** What the answer was made with. It is compared later, to say when an answer is no longer up to date. */
export interface With { issuer: any; files: string | null }
export interface Got { about: About; made: With; answer: Answer }

/** First the quoted answer, which takes a moment, then the one the AI writes, when it may. A new question ends the one
 *  before it. What cannot be written is no failure: the quotations stay. */
export function useAsk(about: About | null, made: With, ai: { on: boolean; replyIn: string }, onAnswer: (got: Got) => void) {
  const [got, setGot] = useState<Got | null>(null);
  const [doing, setDoing] = useState<"" | "looking" | "writing" | "stopped">("");
  const [problem, setProblem] = useState("");
  const [again, setAgain] = useState(0);
  const running = useRef<AbortController | undefined>(undefined), now = useRef({ made, onAnswer });
  useEffect(() => { now.current = { made, onAnswer }; });

  useEffect(() => {
    if (!about) { setGot(null); setDoing(""); setProblem(""); return; }
    const stop = (running.current = new AbortController()), { made, onAnswer } = now.current;
    const send = (write: boolean) => ask(about.question, { write, where: about.where, replyIn: ai.replyIn, issuer: made.issuer ?? undefined }, stop.signal);
    setDoing("looking");
    setProblem("");
    (async () => {
      let quoted: Answer;
      try {
        quoted = await send(false);
        if (stop.signal.aborted) return;
        setGot({ about, made, answer: quoted });
        onAnswer({ about, made, answer: quoted });
      } catch (e) {
        if (!stop.signal.aborted) { setProblem(said(e)); setDoing(""); }
        return;
      }
      // An English question that nothing answers is not sent on: there is nothing to write from. One in another language may
      // have words that only the AI can translate.
      if (!ai.on || !quoted.engine.live || (quoted.status === "not_covered" && quoted.language === "en")) return setDoing("");
      setDoing("writing");
      try {
        const written = await send(true);
        if (!stop.signal.aborted) setGot({ about, made, answer: written });
      } catch (e) {
        if (!stop.signal.aborted) setGot({ about, made, answer: { ...quoted, writtenProblem: said(e) } });
      }
      if (!stop.signal.aborted) setDoing("");
    })();
    return () => stop.abort();
  }, [about, ai.on, ai.replyIn, again]);

  return {
    /** The answer to this question, never the one to the question before. */
    got: got && about && got.about.question === about.question && got.about.where === about.where ? got : null,
    doing, problem, retry: () => setAgain((n) => n + 1), stop: () => { running.current?.abort(); setDoing("stopped"); },
  };
}

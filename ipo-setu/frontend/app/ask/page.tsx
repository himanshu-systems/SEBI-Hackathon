"use client";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { goTo, useHash } from "@/lib/address";
import { AiStatus, api } from "@/lib/api";
import { askedIn, askLink, Where } from "@/lib/ask";
import { forgetAsked, remember, useAsked } from "@/lib/asked";
import { isEmptyCompany, useDraft } from "@/lib/draft";
import { count } from "@/lib/humanise";
import { persistKV, restoreKV } from "@/lib/storage";
import { AppShell } from "@/components/AppShell";
import { AnswerCard } from "@/components/ask/AnswerCard";
import { EXAMPLES } from "@/components/ask/examples";
import { Question, Writing } from "@/components/ask/Question";
import { Got, useAsk } from "@/components/ask/useAsk";
import { useLibrary } from "@/components/files/hooks";
import { ViewerHost } from "@/components/files/PageViewer";
import { RowsSkeleton } from "@/components/Loading";
import { Trouble } from "@/components/studio/Step";
import "@/components/studio/studio.css";
import "@/components/law/law.css";
import "@/components/ask/ask.css";

/* Questions in the reader's own words, about the law, the company's files and its draft. The answer is quoted from its
   source; an AI may add a short text, and then every sentence of it leads to the words that prove it. */

const WRITING = "ipo-ask-writing";

export default function AskPage() {
  return <ViewerHost><Ask /></ViewerHost>;
}

/** Another question on this page. It is a link, so it can be opened in a new tab or sent to somebody. */
function To({ question, where, language, children }: { question: string; where?: Where; language?: string; children?: React.ReactNode }) {
  const address = askLink(question, where);
  return (
    <a href={address} lang={language} onClick={(e) => {
      if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      goTo(address);
      window.scrollTo({ top: 0 });
    }}>{children ?? question}</a>
  );
}

function Ask() {
  const hash = useHash(), draft = useDraft(), files = useLibrary(), before = useAsked();
  const { question, where } = useMemo(() => askedIn(hash), [hash]);
  const [ai, setAi] = useState<AiStatus | null>(null), [writing, setWriting] = useState<Writing>({ on: true, replyIn: "" });
  useEffect(() => { api.aiStatus().then(setAi, () => {}); }, []);
  useEffect(() => { restoreKV(WRITING).then((got) => { try { const w = JSON.parse(got ?? ""); if (typeof w?.on === "boolean" && typeof w.replyIn === "string") setWriting(w); } catch {} }); }, []);

  const issuer = draft?.issuer && !isEmptyCompany(draft.issuer) ? draft.issuer : null, name = issuer?.identity?.legalName || "your company";
  const ready = files.docs?.filter((d) => d.state === "ready"), read = ready ? ready.map((d) => d.id).sort().join(" ") : null;
  const known = draft !== null;                                             // the browser's storage has been read
  const about = useMemo(() => (known && question ? { question, where } : null), [known, question, where]);
  const keep = useCallback((got: Got) => void remember({ ...got.about, language: got.answer.language.slice(0, 2) }), []);
  const asked = useAsk(about, { issuer, files: read }, writing, keep);
  const { got, doing, problem, retry } = asked;
  const changed = got && [got.made.issuer !== issuer && "Your draft", got.made.files !== null && read !== null && got.made.files !== read && "Your files"].filter(Boolean).join(" and ").replace("and Your", "and your");

  useEffect(() => {
    const was = document.title;
    document.title = `${question || "Ask"} · IPO Setu`;
    return () => { document.title = was; };
  }, [question]);

  const go = (q: string, w: Where) => { const address = askLink(q.replace(/\s+/g, " ").trim(), w); if (address === askLink(question, where)) retry(); else goTo(address); };
  const groups = EXAMPLES.filter((g) => !g.draft || issuer);
  return (
    <AppShell current="/ask" crumb={<b>Ask</b>}>
      <div className="sh-head"><div><h1>Ask</h1><p>Ask about the law, your files or your draft, in English or in any of ten Indian languages. You always see the exact words the answer comes from.</p></div></div>
      <div className="ak">
        <div className="ak-main">
          <Question question={question} where={where} busy={doing === "looking"} onAsk={(q) => go(q, where)} onWhere={(w) => goTo(question ? askLink(question, w) : `/ask#in=${w}`)}
            ai={ai} writing={writing} onWriting={(w) => { setWriting(w); persistKV(WRITING, JSON.stringify(w)); }} />
          <p className="sr-only" role="status">{got && !doing ? (got.answer.status === "answered" ? `Answered from ${count(got.answer.sources.length + got.answer.answers.length, "source")}.` : "Nothing answers this question.") : ""}</p>
          {got ? <AnswerCard asked={asked} where={where} stale={changed ?? ""} everywhere={() => go(question, "all")} noFiles={ready?.length === 0 && where !== "law"} />
            : problem ? <Trouble problem={problem} retry={retry} what="The question could not be answered" />
            : question ? <div className="ui-card ak-card ak-wait" aria-busy><RowsSkeleton n={4} sev={false} /></div>
            : (
              <section className="ak-examples" aria-label="Questions to begin with">
                {groups.map((g) => (
                  <div key={g.title}>
                    <h2>{g.title}</h2>
                    <ul>{g.questions.map((q) => <li key={q.question}><To {...q} /></li>)}</ul>
                  </div>
                ))}
              </section>
            )}
        </div>

        <aside className="ak-side" aria-label="What is searched, and earlier questions">
          <section>
            <h2>What is searched</h2>
            <dl>
              <div><dt>The law</dt><dd><Link href="/law">SEBI&rsquo;s rules, and what it has decided to change</Link></dd></div>
              <div><dt>Your draft</dt><dd>{!known ? "" : issuer ? <Link href="/studio">{name}</Link> : <>None yet. <Link href="/studio">Begin one</Link></>}</dd></div>
              <div><dt>Your files</dt><dd>{!files.docs ? "" : ready!.length ? <Link href="/documents">{count(ready!.length, "file")}</Link> : <>None yet. <Link href="/documents">Upload your papers</Link></>}</dd></div>
            </dl>
          </section>
          {before.length > 0 && (
            <section>
              <h2>Earlier questions</h2>
              <ul>{before.map((q) => <li key={q.question}><To question={q.question} where={q.where} language={q.language} /></li>)}</ul>
              <p><button type="button" className="lk" onClick={forgetAsked}>Clear the list</button> <span>It is kept only in this browser.</span></p>
            </section>
          )}
        </aside>
      </div>
    </AppShell>
  );
}

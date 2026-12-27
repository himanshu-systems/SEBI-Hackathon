"use client";
import React, { Suspense, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import { law, lawLink } from "@/lib/law";
import { useAnswer } from "@/lib/useAnswer";
import { AppShell } from "@/components/AppShell";
import { FirstRun } from "@/components/Explain";
import { Card, Notice } from "@/components/ui";
import { RowsSkeleton } from "@/components/Loading";
import { Trouble } from "@/components/studio/Step";
import { At, Read } from "@/components/law/Read";
import { Changes } from "@/components/law/Changes";
import { Numbers } from "@/components/law/Numbers";
import { Updates } from "@/components/law/Updates";
import "@/components/studio/studio.css";
import "@/components/law/law.css";

/* The texts the checks rest on. What is shown stands in the address, so every provision can be linked to and the
   browser's Back button goes to the one read before. */

const VIEWS = [["read", "Read"], ["changes", "What is changing"], ["numbers", "Numbers in use"], ["updates", "Updates"]] as const;
type View = (typeof VIEWS)[number][0];

export default function LawPage() {
  return <Suspense fallback={<Frame reading><Card><RowsSkeleton n={8} sev={false} /></Card></Frame>}><Law /></Suspense>;
}

function Frame({ children, reading }: { children: React.ReactNode; reading?: boolean }) {
  return (
    <AppShell current="/law" crumb={<b>The law</b>}>
      {!reading && <FirstRun id="law" title="Every check here rests on a sentence of the law. This is where you can read it." next="Type the number of a provision, or a word of its title, and press Open.">
        <p>The rules for a public issue stand in SEBI&rsquo;s ICDR Regulations. Chapter IX is the one for small and medium companies. You need not read it all: every result of the checks leads to the exact place.</p>
      </FirstRun>}
      <div className="sh-head"><div><h1>The law</h1><p>The texts the checks rest on, what SEBI has decided to change, and every number taken from them.</p></div></div>
      {children}
    </AppShell>
  );
}

function Law() {
  const asked = useSearchParams();
  const view = (VIEWS.find(([v]) => v === asked.get("view"))?.[0] ?? "read") as View;
  const at: At = { source: asked.get("source") ?? "icdr-2018", ref: asked.get("ref") ?? "", find: asked.get("find") ?? "" };
  const sources = useAnswer("all", law.sources), updates = useAnswer("all", law.updates);
  const known = sources.data?.sources, open = updates.data?.inDoubt.length ?? 0;
  const go = (to: At) => window.history.pushState(null, "", lawLink(to.source, to.ref, to.find));
  const show = (v: View) => window.history.pushState(null, "", v === "read" ? "/law" : `/law?view=${v}`);

  useEffect(() => {
    const was = document.title;
    document.title = `${view === "read" ? at.ref.split(" > ").pop()!.replace(/^Reg /, "Regulation ") || "The law" : VIEWS.find(([v]) => v === view)![1]} · IPO Setu`;
    return () => { document.title = was; };
  }, [view, at.ref]);

  return (
    <Frame reading={view !== "read" || !!at.ref}>
      <div className="sh-seg law-views" role="group" aria-label="What to look at">
        {VIEWS.map(([v, label]) => <button key={v} type="button" aria-pressed={v === view} onClick={() => show(v)}>{label}{v === "updates" && open > 0 && ` (${open} open)`}</button>)}
      </div>
      {open > 0 && view !== "updates" && <Notice tone="amber" word="SEBI has changed a text the checks rest on" action={<button type="button" className="lk" onClick={() => show("updates")}>See what changed</button>}>The checks concerned ask you to confirm until somebody has read the change.</Notice>}
      {view === "changes" ? <Changes /> : view === "numbers" ? <Numbers /> : view === "updates" ? <Updates state={updates} sources={sources} />
        : known ? <Read sources={known} at={at} go={go} />
        : sources.problem ? <Trouble problem={sources.problem} retry={sources.retry} what="The law library could not be loaded" />
        : <Card><RowsSkeleton n={8} sev={false} /></Card>}
    </Frame>
  );
}

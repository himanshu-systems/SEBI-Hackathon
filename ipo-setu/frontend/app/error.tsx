"use client";
/* Shown when a page breaks while it is drawn. The draft is kept in the browser, so nothing typed is lost. Should the draft
   itself be what breaks the page, it can be saved to a file and set aside from here. */
import React, { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { startDraft } from "@/lib/draft";
import { said } from "@/lib/http";
import { AppShell } from "@/components/AppShell";
import { SaveCopy } from "@/components/Copy";
import { Button, Confirm, Notice } from "@/components/ui";

export default function Broken({ error }: { error: unknown }) {
  const page = usePathname(), [problem, setProblem] = useState("");
  useEffect(() => { console.error(error); }, [error]);
  // Loading the page again also helps where drawing it again does not: when the site was updated while this tab was open.
  const again = () => window.location.reload();
  const anew = async () => { try { startDraft(await api.blank()); again(); } catch (e) { setProblem(said(e)); } };
  return (
    <AppShell current={page} crumb={<b>This page stopped</b>}>
      <div className="sh-head"><div>
        <h1>This page stopped working</h1>
        <p>Your draft is still in this browser, and your files are still on the server. Load the page again first.</p>
      </div></div>
      <div className="btnrow"><Button variant="primary" onClick={again}>Load the page again</Button></div>
      <h2 className="broken-h">If it stops again</h2>
      <p className="broken-note">Save a copy of your draft, then begin with an empty form. If the other pages work after that, something in the draft was the cause: send the copy and the lines below to whoever runs this site.</p>
      <div className="btnrow"><SaveCopy /><Confirm size="sm" label="Start an empty form" question="Your draft in this browser will be replaced. Files you uploaded stay." sure="Replace my draft" onConfirm={anew} /></div>
      {problem && <Notice tone="red" word="That did not work">{problem}</Notice>}
      <pre className="broken-why">{page}{"\n"}{error instanceof Error ? `${error.name}: ${error.message}` : String(error)}</pre>
    </AppShell>
  );
}

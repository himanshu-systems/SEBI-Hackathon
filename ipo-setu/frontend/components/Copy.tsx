"use client";
/* Saving the draft to a file, and opening such a file again. */
import React, { useRef, useState } from "react";
import { openCopy, saveCopy } from "@/lib/copy";
import { said } from "@/lib/http";
import { Button, BtnVariant, Notice, Size } from "./ui";

export function SaveCopy({ size = "sm", variant = "secondary" }: { size?: Size; variant?: BtnVariant }) {
  const [file, setFile] = useState("");
  return (
    <span className="ui-copy">
      <Button size={size} variant={variant} onClick={() => saveCopy().then(setFile)}>Save a copy</Button>
      <span role="status">{file && `${file} is in your downloads.`}</span>
    </span>
  );
}

/** `has` is the company whose draft would be replaced: that is asked about first. */
export function OpenCopy({ has, size = "sm" }: { has?: string; size?: Size }) {
  const input = useRef<HTMLInputElement>(null);
  const [chosen, setChosen] = useState<File | null>(null), [busy, setBusy] = useState(false), [problem, setProblem] = useState("");
  const open = async (file: File) => {
    setChosen(null); setBusy(true); setProblem("");
    try { await openCopy(file); } catch (e) { setProblem(said(e)); } finally { setBusy(false); }
  };
  return (
    <>
      <Button size={size} loading={busy} onClick={() => input.current?.click()}>Open a saved copy</Button>
      <input ref={input} type="file" hidden accept=".json,application/json" aria-label="Open a saved copy"
             onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) { setProblem(""); if (has) setChosen(f); else void open(f); } }} />
      {chosen && (
        <Notice tone="amber" word="Replace this draft?" action={<><Button size="sm" variant="danger" onClick={() => open(chosen)}>Replace my draft</Button><Button size="sm" onClick={() => setChosen(null)}>Cancel</Button></>}>
          {chosen.name} takes the place of your draft of {has} in this browser. Files you uploaded stay.
        </Notice>
      )}
      {problem && <Notice tone="red" word="The file was not opened">{problem}</Notice>}
    </>
  );
}

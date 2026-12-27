"use client";
import React, { useMemo, useState } from "react";
import Link from "next/link";
import { api, download } from "@/lib/api";
import { bytes, count } from "@/lib/humanise";
import { said } from "@/lib/http";
import { accepted, TEXTS } from "@/lib/texts";
import { useAnswer } from "@/lib/useAnswer";
import { STAGES, Working } from "../Loading";
import { Button, Notice } from "../ui";
import { Step, StepProps } from "./Step";

type Kind = "prospectus" | "dap";
const list = (x: string[]) => (x.length < 2 ? x.join("") : `${x.slice(0, -1).join(", ")} and ${x[x.length - 1]}`);

/** The two documents of this company, with what they are called for the way it sells its shares. */
export function documentsOf(issuer: any): { kind: Kind; title: string; file: string; about: string }[] {
  const fixed = issuer?.offer?.mechanism === "FIXED_PRICE";
  const name = (issuer?.identity?.legalName || "Draft").replace(/[^\p{L}\p{M}\p{N}&().-]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 120) || "Draft";
  return [
    { kind: "prospectus", title: fixed ? "Draft prospectus" : "Draft red herring prospectus (DRHP)", file: `${name}-${fixed ? "Draft-Prospectus" : "DRHP"}.docx`,
      about: "The full offer document with every chapter the regulation asks for. The basis for the price and the discussion of your results are worked out from your accounts." },
    { kind: "dap", title: "Draft abridged prospectus", file: `${name}-DAP.docx`, about: "The short form that goes out with the application form, in the order the regulation prescribes." },
  ];
}

export function GenerateStep({ issuer, ai, go, onDone }: StepProps & { onDone: () => void }) {
  const [busy, setBusy] = useState<Kind | null>(null), [problem, setProblem] = useState(""), [done, setDone] = useState("");
  const [fill, setFill] = useState(true);
  const checks = useAnswer(issuer, api.validate), counts = checks.data?.summary.counts;
  const missing = useMemo(() => TEXTS.filter((t) => !accepted(issuer, t.key)), [issuer]);
  const withAi = fill && missing.length > 0;

  const make = async (kind: Kind, file: string) => {
    setBusy(kind); setProblem(""); setDone("");
    try {
      const blob = await (kind === "dap" ? api.generateDap : api.generateProspectus)(issuer, withAi);
      download(blob, file);
      setDone(`${file} (${bytes(blob.size)}) is in your downloads.`);
      onDone();
    } catch (e) { setProblem(said(e)); }
    finally { setBusy(null); }
  };

  return (
    <Step at={6} title="Make the documents" onNext={() => go(7)}
          sub="Both documents are made from the same data, so they cannot contradict each other. What nobody has answered yet, and what is only known once the price is set, is printed as [●].">
      {counts && (counts.RED + counts.NEEDS_INPUT > 0) && (
        <Notice tone={counts.RED ? "red" : "needs"} word="Still a draft" action={<Button size="sm" onClick={() => go(4)}>See the checks</Button>}>
          {list([counts.RED ? `${count(counts.RED, "check")} blocking` : "", counts.NEEDS_INPUT ? `${count(counts.NEEDS_INPUT, "answer")} missing` : ""].filter(Boolean))}. You can make the documents all the same, to read them.
        </Notice>
      )}
      {missing.length > 0 && (
        <div className="gn-fill">
          <label className="chk"><input type="checkbox" checked={fill} onChange={(e) => setFill(e.target.checked)} />Draft the texts you have not accepted yet: {list(missing.map((t) => t.title.toLowerCase()))}</label>
          <p className="uf-hint">They are marked as drafts in the document. {ai?.live ? "The AI needs a few minutes for them. " : ""}<button type="button" className="lk" onClick={() => go(5)}>Read and accept them first</button></p>
        </div>
      )}
      {documentsOf(issuer).map((d) => (
        <div className="doccard" key={d.kind}>
          <h3 className="doccard-h">{d.title}</h3>
          <p className="uf-hint">{d.about}</p>
          <div className="btnrow">
            <Button variant={d.kind === "prospectus" ? "primary" : "secondary"} loading={busy === d.kind} disabled={!!busy} onClick={() => make(d.kind, d.file)}>Download as Word file</Button>
            {d.kind === "prospectus" && <Link className="btn btn-ghost btn-md" href="/preview">Read it on screen</Link>}
          </div>
        </div>
      ))}
      {busy && <Working stages={[...(withAi ? STAGES.narrative : STAGES.generate)]} />}
      {problem && <Notice tone="red" word="The document was not made">{problem}</Notice>}
      <div aria-live="polite">{done && <Notice tone="green" word="Downloaded">{done}</Notice>}</div>
    </Step>
  );
}

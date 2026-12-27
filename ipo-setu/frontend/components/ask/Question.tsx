"use client";
/* The box a question is typed into, where to look for the answer, and in which language the AI may write it. */
import React, { useEffect, useRef, useState } from "react";
import type { AiStatus } from "@/lib/api";
import { LANGUAGES, LONGEST, Where } from "@/lib/ask";
import { Button, Select } from "../ui";

const PLACES: [Where, string][] = [["all", "Everything"], ["law", "The law"], ["documents", "My files and draft"]];
export interface Writing { on: boolean; replyIn: string }

export function Question({ question, where, busy, onAsk, onWhere, ai, writing, onWriting }: {
  question: string; where: Where; busy: boolean; onAsk: (question: string) => void; onWhere: (where: Where) => void;
  ai: AiStatus | null; writing: Writing; onWriting: (w: Writing) => void;
}) {
  const [text, setText] = useState(question), box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => setText(question), [question]);
  const send = (e?: React.FormEvent) => { e?.preventDefault(); if (text.trim()) onAsk(text); else box.current?.focus(); };
  return (
    <form className="ak-ask" onSubmit={send} aria-label="Ask a question">
      <label htmlFor="ak-box" className="sr-only">Your question</label>
      <textarea id="ak-box" ref={box} className="ak-box" rows={2} value={text} maxLength={LONGEST} {...{ enterKeyHint: "send" }} placeholder="How much must the promoters keep after the issue?"
        aria-describedby={text.length > LONGEST - 120 ? "ak-left" : undefined}
        onChange={(e) => setText(e.target.value)}
        // While a word is being put together by an Indian-language keyboard, Enter belongs to the keyboard.
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) send(e); }} />
      {text.length > LONGEST - 120 && <p id="ak-left" className="ak-left">{text.length} of {LONGEST} characters</p>}
      <div className="ak-row">
        <span className="ak-in" id="ak-in">Look in</span>
        <div className="sh-seg" role="group" aria-labelledby="ak-in">
          {PLACES.map(([w, label]) => <button key={w} type="button" aria-pressed={w === where} onClick={() => onWhere(w)}>{label}</button>)}
        </div>
        <Button variant="primary" type="submit" loading={busy}>Ask</Button>
      </div>
      {ai?.live && (
        <div className="ak-ai">
          <label><input type="checkbox" checked={writing.on} onChange={(e) => onWriting({ ...writing, on: e.target.checked })} /> Also write a short answer with AI</label>
          {writing.on && (
            <span className="ak-reply"><label htmlFor="ak-reply">in</label>
              <Select id="ak-reply" value={writing.replyIn} onChange={(e) => onWriting({ ...writing, replyIn: e.target.value })}>
                <option value="">the language of the question</option>
                {LANGUAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
              </Select>
            </span>
          )}
          {writing.on && <p>Your question and the passages found for it are then sent to {ai.provider}.</p>}
        </div>
      )}
    </form>
  );
}

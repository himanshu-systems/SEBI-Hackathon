"use client";
/* The merchant banker's desk. The program prepares and checks; a person reads every chapter, ticks the due-diligence
   list and signs. Each action is written to a record that shows if anybody altered it afterwards. */
import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api, ChecklistItem, ReviewSectionItem, ReviewSession, ReviewStatus } from "@/lib/api";
import { count, day, moment } from "@/lib/humanise";
import { said } from "@/lib/http";
import { RowsSkeleton } from "../Loading";
import { Badge, Button, Confirm, Input, Notice, Stat, Tone } from "../ui";
import { Cite, SEVERITY } from "./Finding";
import { Fold, Step, StepProps, Trouble } from "./Step";

const STATUS: Record<ReviewStatus, { word: string; tone: Tone }> = {
  pending: { word: "To read", tone: "neutral" }, in_review: { word: "Being read", tone: "accent" },
  approved: { word: "Approved", tone: "green" }, flagged: { word: "Sent back", tone: "red" },
};
const WHO = "ipo-reviewer";
const kept = (): string => { try { return localStorage.getItem(WHO) ?? ""; } catch { return ""; } };

export function ReviewStep({ issuer, go, onCertified }: StepProps & { onCertified: () => void }) {
  const [sess, setSess] = useState<ReviewSession | null>(null);
  const [problem, setProblem] = useState(""), [busy, setBusy] = useState("");
  const [open, setOpen] = useState<string | null>(null), [record, setRecord] = useState(false);
  const lead = issuer.intermediaries?.leadManagers?.[0]?.contactPerson;
  const [actor, setActor] = useState(() => kept() || (lead ? `${lead} (lead manager)` : ""));
  const asked = useRef(0);

  const load = useCallback(async (reset = false) => {
    const mine = ++asked.current;
    setBusy("load"); setProblem("");
    try { const s = await api.reviewInit(issuer, reset); if (mine === asked.current) setSess(s); }
    catch (e) { if (mine === asked.current) setProblem(said(e)); }
    finally { if (mine === asked.current) setBusy(""); }
  }, [issuer]);
  useEffect(() => { void load(); }, [load]);

  /** Nothing here is shown as done before the server has written it down. */
  const act = async (key: string, what: () => Promise<ReviewSession>): Promise<boolean> => {
    setBusy(key); setProblem("");
    try { setSess(await what()); return true; } catch (e) { setProblem(said(e)); return false; } finally { setBusy(""); }
  };
  const who = actor.trim() || "Reviewer";
  const setSection = (id: string, body: { status?: ReviewStatus; comment?: string }) => act(id, () => api.reviewSection(sess!.id, id, { ...body, actor: who }));
  const tick = (id: string, on: boolean) => act(id, () => api.reviewChecklist(sess!.id, id, on, who));
  const certify = async () => { if (await act("certify", () => api.reviewCertify(sess!.id, who, issuer))) onCertified(); };

  const g = sess?.gate, groups = [...new Set(sess?.sections.map((s) => s.group) ?? [])];
  const changed = sess?.sections.filter((s) => s.changed) ?? [];
  return (
    <Step at={7} title="Review and sign-off"
          sub="Your merchant banker reads each chapter, goes through the due-diligence list of the regulation, and certifies. The program does the preparing and the checking. It does not sign.">
      <Trouble problem={problem} retry={() => void load()} what={sess ? "That was not recorded" : "The review cannot be opened"} />
      {!sess && !problem && <RowsSkeleton n={8} />}
      {sess && g && (
        <>
          {!sess.recordIntact && <Notice tone="red" word="The record was altered">An entry was changed after it was written. Do not rely on this review. Start it again.</Notice>}
          {sess.lawChanges.length > 0 && (
            <Notice tone="amber" word="The law has changed" action={<Link className="btn btn-secondary btn-sm" href="/law">See what changed</Link>}>
              {sess.lawChanges.map((c) => c.title).join(", ")}: not yet read by anybody here. Checks that rest on it wait for that.
            </Notice>
          )}
          {changed.length > 0 && <Notice tone="amber" word="Read again">{count(changed.length, "chapter has", "chapters have")} changed since {changed.length === 1 ? "it was" : "they were"} approved: {changed.map((s) => s.title).join(", ")}.</Notice>}
          <div className="uf nt-name">
            <label className="uf-label" htmlFor="rv-who">You are</label>
            <Input id="rv-who" value={actor} maxLength={120} placeholder="Name and firm" autoComplete="name" onChange={(e) => { setActor(e.target.value); try { localStorage.setItem(WHO, e.target.value); } catch { /* asked again next time */ } }} />
            <p className="uf-hint">Written into the record with everything you do here.</p>
          </div>
          <div className="sh-tiles rv-tiles">
            <Stat label="Chapters approved" value={`${g.approved} of ${g.sectionsTotal}`} tone={g.approved === g.sectionsTotal ? "green" : "neutral"} />
            <Stat label="Due-diligence list" value={`${g.checklistDone} of ${g.checklistTotal}`} tone={g.checklistDone === g.checklistTotal ? "green" : "neutral"} />
            <Stat label="Checks blocking" value={g.redFindings} tone={g.redFindings ? "red" : "green"} />
            <Stat label="Answers missing" value={g.needsInput ?? 0} tone={g.needsInput ? "needs" : "green"} />
          </div>
          <h3 className="st-h3">Chapters</h3>
          {groups.map((name) => (
            <div key={name}>
              <h4 className="grouphd">{name}</h4>
              {sess.sections.filter((s) => s.group === name).map((s) => (
                <Fold key={s.id} open={open === s.id} onFlip={() => setOpen(open === s.id ? null : s.id)} head={<><span className="secnum">{s.num}</span> {s.title}</>}
                      side={<>{s.changed && <Badge tone="amber">Changed</Badge>}{s.comments.length > 0 && <Badge>{count(s.comments.length, "comment")}</Badge>}<Badge tone={STATUS[s.status].tone} dot>{STATUS[s.status].word}</Badge></>}>
                  <Chapter s={s} busy={busy === s.id} onSet={(body) => setSection(s.id, body)} />
                </Fold>
              ))}
            </div>
          ))}
          <h3 className="st-h3">Due-diligence list</h3>
          <p className="uf-hint">From Schedule V of the regulation. Tick what you have satisfied yourself of.</p>
          <ul className="rv-list">{sess.checklist.map((it) => <Item key={it.id} it={it} busy={busy === it.id} onTick={(on) => void tick(it.id, on)} />)}</ul>

          <div className="rv-sign">
            {sess.certifiedBy ? (
              <p className="gatebar ready"><span aria-hidden>✓ </span>Certified by <b>{sess.certifiedBy}</b> on {day(sess.certifiedAt!)}.</p>
            ) : g.ready ? <p className="gatebar ready"><span aria-hidden>✓ </span>Everything is read, ticked and answered. It can be certified.</p> : (
              <div className="gatebar notready"><b>Not ready to certify</b><ul>{g.blockers.map((b) => <li key={b}>{b}</li>)}</ul></div>
            )}
            <div className="btnrow">
              <Button variant="primary" loading={busy === "certify"} disabled={!!busy || !g.ready || !!sess.certifiedBy} onClick={certify}>Certify the due diligence</Button>
              {(g.redFindings > 0 || !!g.needsInput) && <Button onClick={() => go(4)}>See the checks</Button>}
              <span className="spacer" />
              <Confirm size="sm" label="Start the review again" question="All approvals, ticks and comments are cleared. The record keeps that you did this." sure="Clear the review" onConfirm={() => void load(true)} />
            </div>
          </div>
          <Fold open={record} onFlip={() => setRecord(!record)} head="Record of everything done here" side={count(sess.audit.length, "entry", "entries")}>
            <p className="uf-hint">{sess.recordIntact ? "Each entry is sealed with the one before it, so a later change would show." : ""}{sess.lawAsOn ? ` Checked against the law as of ${day(sess.lawAsOn)}.` : ""}</p>
            <div className="audit">{[...sess.audit].reverse().map((a, i) => (
              <div className="auditrow" key={i}><span className="at">{moment(a.at)}</span><span className="actor">{a.actor}</span><span className="act">{a.action}</span><span className="det">{a.detail}</span></div>
            ))}</div>
          </Fold>
        </>
      )}
    </Step>
  );
}

function Chapter({ s, busy, onSet }: { s: ReviewSectionItem; busy: boolean; onSet: (body: { status?: ReviewStatus; comment?: string }) => Promise<boolean> }) {
  const [text, setText] = useState(""), id = React.useId();
  const say = async (status?: ReviewStatus) => { if (await onSet({ status, comment: text.trim() || undefined })) setText(""); };
  return (
    <>
      <p><Link href={`/preview#${s.id}`}>Read this chapter</Link></p>
      {s.comments.map((c, i) => <div className="cmt" key={i}><b>{c.author}</b>, {moment(c.at)}<br />{c.text}</div>)}
      <div className="uf"><label className="uf-label" htmlFor={id}>Comment</label>
        <textarea id={id} className="ui-input" rows={2} maxLength={4000} value={text} placeholder="What has to change, or what you checked" onChange={(e) => setText(e.target.value)} /></div>
      <div className="btnrow">
        <Button size="sm" variant="primary" loading={busy} disabled={busy} onClick={() => say("approved")}>Approve</Button>
        <Button size="sm" disabled={busy} onClick={() => say("flagged")}>Send back</Button>
        <Button size="sm" disabled={busy} onClick={() => say("in_review")}>Mark as being read</Button>
        <Button size="sm" variant="ghost" disabled={busy || !text.trim()} onClick={() => say()}>Only comment</Button>
      </div>
      {s.updatedBy && <p className="uf-hint">Last by {s.updatedBy}{s.updatedAt ? `, ${moment(s.updatedAt)}` : ""}.</p>}
    </>
  );
}

function Item({ it, busy, onTick }: { it: ChecklistItem; busy: boolean; onTick: (on: boolean) => void }) {
  const id = React.useId();
  return (
    <li className="ddrow" aria-busy={busy}>
      <input id={id} type="checkbox" checked={it.checked} disabled={busy} onChange={(e) => onTick(e.target.checked)} />
      <div>
        <label className="ddtext" htmlFor={id}>{it.text}</label>
        <Cite text={it.citation} refs={it.ref ? [it.ref] : undefined} />
        {it.findings?.map((f, i) => <p className="rv-find" key={i}><Badge tone={SEVERITY[f.severity].tone} dot>{SEVERITY[f.severity].word}</Badge> {f.title}</p>)}
        {it.checked && it.checkedBy && <p className="uf-hint">Ticked by {it.checkedBy}{it.checkedAt ? `, ${moment(it.checkedAt)}` : ""}</p>}
      </div>
    </li>
  );
}

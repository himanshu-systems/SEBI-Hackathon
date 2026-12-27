"use client";
/* A text of the law to read: what is in it on one side, the provision on the other. */
import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ApiError, said } from "@/lib/http";
import { calm, fullName, headingOf, omittedText, whereIn } from "@/lib/clauses";
import { count, day } from "@/lib/humanise";
import { useIssuer } from "@/lib/draft";
import { useAnswer } from "@/lib/useAnswer";
import { askLink } from "@/lib/ask";
import { Chapter, chapters, entryOf, law, lawLink, LawSource, LawStatus, narrowed, Provision, quantity, STATUS } from "@/lib/law";
import { Badge, Button, Card, Empty, Field, GroupedSelect, Input, Notice, Skeleton } from "../ui";
import { RowsSkeleton } from "../Loading";
import { Fold, Trouble } from "../studio/Step";
import { Changed, LawText } from "./words";
import { ComingHere } from "./Changes";

export interface At { source: string; ref: string; find: string }

const KINDS: [LawStatus, string][] = [["in_force", "In force"], ["approved", "Decided, not yet law"], ["proposed", "Proposals"], ["notes", "Our notes"]];
const MEANS: Record<LawStatus, string> = {
  in_force: "This applies today. Only texts like this one can make a check fail.",
  approved: "SEBI's Board has decided this. It becomes law only when SEBI notifies it, and until then nothing in it applies.",
  proposed: "SEBI asked the public what it thinks of this. Nothing in it applies.",
  notes: "Written by the makers of this program to explain the steps. It is neither law nor SEBI's words.",
};
/** A link that opens the provision on this page, and in a new tab when somebody asks for one. */
function Here({ source, name, open, ...rest }: { source: string; name: string; open: (ref: string) => void } & React.AnchorHTMLAttributes<HTMLAnchorElement>) {
  return <a href={lawLink(source, name)} {...rest} onClick={(e) => { if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return; e.preventDefault(); open(name); }} />;
}
const paged = (ref: string) => /^Page \d+$/.test(ref);
/** Where most people begin, by the kind of issue. Titles come from the text itself. */
const BEGIN = {
  sme: ["Reg 228", "Reg 229", "Reg 230", "Reg 236", "Reg 238", "Reg 246", "Reg 247", "Reg 253", "Reg 260", "Reg 261", "Reg 262"],
  main: ["Reg 6", "Reg 7", "Reg 14", "Reg 16", "Reg 25", "Reg 31", "Reg 32", "Reg 41", "Reg 45"],
};

export function Read({ sources, at, go }: { sources: LawSource[]; at: At; go: (to: At) => void }) {
  const source = sources.find((s) => s.id === at.source) ?? sources[0];
  const contents = useAnswer(source.id, law.contents);
  const provision = useAnswer(at.ref ? `${source.id}\n${at.ref}` : null, (key) => law.provision(source.id, key.slice(source.id.length + 1)));
  const [list, setList] = useState(!at.ref);                // on a phone the contents fold away once something is open
  const moved = useRef(false), head = useRef<HTMLHeadingElement>(null);
  const got = provision.problem ? null : provision.data, all = useMemo(() => chapters(contents.data?.parts ?? []), [contents.data]);
  const shown = got && got.passages[0]?.source.id !== undefined && got.passages[0].source.id !== source.id ? null : got;

  const open = (ref: string, id = source.id) => { moved.current = true; setList(!ref); go({ source: id, ref, find: "" }); };
  useEffect(() => {
    if (at.ref && !shown) return;
    const mark = at.find ? document.querySelector(".lr-text mark") : null;
    if (mark) mark.scrollIntoView({ block: "center" });
    else if (moved.current) head.current?.scrollIntoView({ block: "nearest" });
    if (moved.current) head.current?.focus({ preventScroll: true });
    moved.current = false;
  }, [shown, at.find, at.ref, source.id]);

  return (
    <div className="lr">
      <Contents key={source.id} source={source} sources={sources} all={all} problem={contents.problem} loading={contents.loading} retry={contents.retry}
        now={shown?.ref ?? at.ref} near={shown?.before ?? ""} open={open} shut={!list} onList={() => setList((x) => !x)} />
      <div className="lr-main" aria-busy={provision.loading}>
        {provision.problem ? <NotThere problem={provision.problem} retry={provision.retry} source={source} />
          : at.ref && !shown ? <Card><Skeleton w="38%" h={11} /><Skeleton w="62%" h={24} /><div className="lr-wait">{[96, 90, 94, 72, 88, 60].map((w, i) => <Skeleton key={i} w={`${w}%`} h={12} />)}</div></Card>
          : shown ? <Text source={source} got={shown} find={at.find} all={all} head={head} open={open} />
          : <About source={source} all={all} head={head} open={open} />}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- the contents */

function Contents({ source, sources, all, now, near, open, problem, loading, retry, shut, onList }: {
  source: LawSource; sources: LawSource[]; all: Chapter[]; now: string; near: string; open: (ref: string, id?: string) => void;
  problem: string; loading: boolean; retry: () => void; shut: boolean; onList: () => void;
}) {
  const [typed, setTyped] = useState("");
  const [none, setNone] = useState("");
  const [trouble, setTrouble] = useState("");
  const [busy, setBusy] = useState(false);
  const [flipped, setFlipped] = useState<Record<string, boolean>>({});
  const list = useMemo(() => (typed.trim() ? narrowed(all, typed) : all), [all, typed]);
  const chapterOf = (ref: string) => (ref ? all.find((c) => c.parts.some((p) => p.provisions.some((x) => x.ref === ref)))?.title : undefined);
  const current = useMemo(() => entryOf(all, now), [all, now]);
  const here = chapterOf(current) ?? chapterOf(entryOf(all, near));       // what was omitted stood after the one before it
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {                                         // the list alone, never the page
    const list = box.current, link = list?.querySelector("[aria-current]");
    if (!list || !link) return;
    const at = link.getBoundingClientRect(), of = list.getBoundingClientRect();
    if (at.top < of.top || at.bottom > of.bottom) list.scrollTop += at.top - of.top - of.height / 3;
  }, [here, now]);

  const find = async (e: React.FormEvent) => {
    e.preventDefault();
    const what = typed.trim();
    if (!what || busy) return;
    setNone(""); setTrouble(""); setBusy(true);
    try {
      const got = await law.provision(source.id, what);
      open(got.absent || got.omitted?.ref || got.ref); setTyped("");         // by its proper name, however it was typed
    } catch (error) {
      const first = narrowed(all, what)[0]?.parts[0].provisions[0].ref;
      if (!(error instanceof ApiError) || error.statusCode !== 404) setTrouble(said(error));
      else if (first) { open(first); }
      else setNone(what);
    } finally { setBusy(false); }
  };

  return (
    <aside className={`lr-side${shut ? " is-shut" : ""}`} aria-label="Contents">
      <Card pad={false}>
        <div className="lr-find">
          <GroupedSelect ariaLabel="Text" value={source.id} onChange={(id) => open("", id)}
            groups={KINDS.map(([k, label]) => ({ label, options: sources.filter((s) => s.status === k).map((s) => ({ value: s.id, label: s.short })) })).filter((g) => g.options.length)} />
          <form onSubmit={find} role="search">
            <Field label="Provision, or a word of its title" htmlFor="law-find">
              <div className="lr-box">
                <Input id="law-find" type="search" value={typed} maxLength={200} autoComplete="off" placeholder={source.kind === "notes" ? "How long" : paged(all[0]?.parts[0]?.provisions[0]?.ref ?? "") ? "Page 16" : source.id.startsWith("scrr") ? "19(2)(b)" : "230(1)"}
                  onChange={(e) => { setTyped(e.target.value); setNone(""); setTrouble(""); }} />
                <Button variant="primary" type="submit" loading={busy} disabled={!typed.trim()}>Open</Button>
              </div>
            </Field>
          </form>
          <div aria-live="polite">
            {none && <p className="lr-none">{source.short} has nothing called “{none}”. To search what the law says, <Link href={askLink(none, "law")}>ask it as a question</Link>.</p>}
          </div>
          <Trouble problem={trouble} retry={() => setTrouble("")} what="That could not be looked up" />
          <button type="button" className="lk lr-flip" aria-expanded={!shut} onClick={onList}>{shut ? "Show the contents" : "Hide the contents"}</button>
        </div>
        <nav className="lr-list" aria-label={`What is in ${source.short}`} ref={box}>
          <Trouble problem={problem} retry={retry} what="The contents could not be loaded" />
          {loading && !all.length && <div className="lr-listwait"><RowsSkeleton n={8} sev={false} /></div>}
          {typed.trim() && !list.length && !none && <p className="lr-none">Nothing here is called that. Press Open to look it up by its number.</p>}
          {list.map((c) => {
            const on = typed.trim() ? !(flipped[`?${c.title}`] ?? false) : flipped[c.title] ?? c.title === here;
            const key = typed.trim() ? `?${c.title}` : c.title;
            const only = c.parts.length === 1 && c.parts[0].provisions.length === 1 ? c.parts[0].provisions[0] : null;
            if (only) return <div key={key} className="fold"><Here className="lr-only" source={source.id} name={only.ref} open={open} aria-current={only.ref === current ? "true" : undefined}>{calm(c.title)}</Here></div>;
            return (
              <Fold key={key} open={on} onFlip={() => setFlipped((f) => ({ ...f, [key]: typed.trim() ? on : !on }))} head={calm(c.title)}>
                {c.parts.map((p, i) => (
                  <div key={i} className="lr-group">
                    {p.title && <p className="lr-sub">{p.title.split(" > ").map(calm).join(", ")}</p>}
                    <ul>
                      {p.provisions.map((x) => (
                        <li key={x.ref}>
                          <Here source={source.id} name={x.ref} open={open} aria-current={x.ref === current ? "true" : undefined}>
                            {source.kind === "notes" ? <span>{x.title || x.ref}</span> : <><b>{short(x.ref, c.title)}</b>{x.title && <span>{x.title}</span>}</>}
                          </Here>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </Fold>
            );
          })}
        </nav>
      </Card>
    </aside>
  );
}

/** Inside "Schedule XIV: …" the name of the schedule need not be said again. */
const short = (ref: string, chapter: string): string => {
  const [top, ...rest] = ref.split(", ");
  return rest.length && chapter.toLowerCase().startsWith(top.toLowerCase()) ? rest.join(", ").replace(/^./, (c) => c.toUpperCase()) : ref;
};

/* --------------------------------------------------------------- the provision */

function NotThere({ problem, retry, source }: { problem: string; retry: () => void; source: LawSource }) {
  const missing = /^\S.* has no /.test(problem);
  return missing
    ? <Card><Empty icon="§" title={problem.replace(/\bReg (?=\d)/, "Regulation ")} body={`Choose from the contents of ${source.short}, or type another number.`} /></Card>
    : <Card><Trouble problem={problem} retry={retry} what="The text could not be loaded" /></Card>;
}

function Where({ source, page, gone, about }: { source: LawSource; page?: number; gone?: boolean; about?: boolean }) {
  return (
    <p className="lr-meta">
      {gone ? <Badge tone="amber" dot>No longer law</Badge> : <Badge tone={STATUS[source.status].tone} dot>{STATUS[source.status].label}</Badge>}
      {!about && <span>{source.title}</span>}
      {source.as_of && <span>{source.kind === "regulation" || source.kind === "rules" ? "as amended up to" : source.kind === "notes" ? "written on" : "of"} {day(source.as_of)}</span>}
      {source.url && page && <a href={`${source.url}#page=${page}`} target="_blank" rel="noreferrer">On SEBI&rsquo;s site, page {page}<span className="sr-only"> (opens in a new tab)</span></a>}
    </p>
  );
}

function Text({ source, got, find, all, head, open }: {
  source: LawSource; got: Provision; find: string; all: Chapter[]; head: React.RefObject<HTMLHeadingElement>; open: (ref: string) => void;
}) {
  const { path, title, name } = headingOf(got.passages, got.ref);
  const pages = paged(got.ref) ? new Set(all.flatMap((c) => c.parts.flatMap((p) => p.provisions.map((x) => x.ref)))).size : 0;
  const parts = useMemo(() => got.passages.map((p) => ({ text: p.text, spans: find ? whereIn(p.text, find) : undefined })), [got, find]);
  const marked = !find || parts.some((p) => p.spans?.length);
  const rules = source.kind === "rules", gone = got.omitted;
  const was = useMemo(() => { const o = got.omitted && omittedText(got.omitted.prior, got.omitted.ref); return o && { ...o, passages: [{ text: o.text }] }; }, [got]);
  const step = (ref: string, word: string) => ref && <Here source={source.id} name={ref} open={open} rel={word === "Before" ? "prev" : "next"}>
    <span className="lr-stepword">{word}</span><span>{fullName(ref.split(" > ").pop()!)}</span></Here>;
  let said = "";
  return (
    <article className="ui-card lr-card" aria-labelledby="law-title">
      <header className="lr-head">
        {path.length > 0 && <p className="lr-path">{path.map(calm).join(", ")}</p>}
        <h2 id="law-title" ref={head} tabIndex={-1}>{name}{pages > 0 && <small> of {pages}</small>}{(title || was?.title) && <span>. {title || was?.title}</span>}</h2>
        <Where source={source} page={pages ? Number(got.ref.slice(5)) : got.passages[0]?.page[0]} gone={!!gone && !got.passages.length} />
        <nav className="lr-steps" aria-label="Before and after">
          {step(got.before, "Before")}{step(got.after, "After")}
          {got.whole && got.whole !== got.ref && <Here className="lr-whole" source={source.id} name={got.whole} open={open}>The whole of {fullName(got.whole)}</Here>}
        </nav>
      </header>
      <div className="lr-text">
        {got.absent && <Notice tone="amber" word={`${source.short} has no ${fullName(got.absent)}`}>This is {fullName(got.ref)}, where it would stand.</Notice>}
        {gone && (
          <Notice tone="amber" word={`${fullName(gone.ref)} is no longer law`}>
            It was taken out{gone.wef && ` with effect from ${day(gone.wef)}`}{/^\((.+)\) (\d{4})$/.test(gone.by) && ` by the ${gone.by.replace(/^\((.+)\) (\d{4})$/, `$1 ${rules ? "Rules" : "Regulations"}, $2`)}`}.
          </Notice>
        )}
        {source.status !== "in_force" && <Notice tone={STATUS[source.status].tone}>{MEANS[source.status]}</Notice>}
        {!marked && <Notice word="The quoted words were not found here">The text may have changed since the answer was given. This is the provision as it stands today.</Notice>}
        <ComingHere changes={got.coming} />
        {was?.text && !got.passages.length && <><p className="lr-was">It read:</p><LawText passages={was.passages} /></>}
        <LawText long={parts.length > 40} passages={parts} asked={find ? "" : got.ref}
          before={(i) => {
            const own = got.passages[i].heading.split(" > ").pop() ?? "", last = said;
            said = own;
            const under = i > 0 && own && own !== last && !plain(parts[i].text).startsWith(plain(own).slice(0, 40)) ? own : "";
            return under ? <h3 className="lt-sub">{calm(under)}</h3> : null;
          }}
          after={(i) => <Changed all={got.passages[i].meta.amendments} rules={rules} />} />
      </div>
      {(got.numbers.length > 0 || got.checks.length > 0) && (
        <footer className="lr-foot">
          {got.numbers.length > 0 && (
            <section aria-labelledby="law-numbers"><h3 id="law-numbers">Numbers the checks take from here</h3>
              <dl className="lr-numbers">{got.numbers.map((n) => (
                <div key={n.id}><dt>{n.name}</dt><dd><b>{quantity(n.value, n.unit)}</b>{n.from && <span>since {day(n.from)}</span>}{n.changes && <span className="lr-soon">{n.then != null && n.then !== n.value ? `${quantity(n.then, n.unit)} once the change is law` : "falls away once the change is law"}</span>}</dd></div>
              ))}</dl>
            </section>
          )}
          {got.checks.length > 0 && (
            <section aria-labelledby="law-checks"><h3 id="law-checks">{count(got.checks.length, "check")} {got.checks.length === 1 ? "rests" : "rest"} on it</h3>
              <ul className="lr-checks">{got.checks.map((c) => <li key={c.rule_id}><span className="rid">{c.rule_id}</span>{c.title}</li>)}</ul>
              <p className="lr-more"><Link href="/findings">See what they find in your draft</Link></p>
            </section>
          )}
        </footer>
      )}
    </article>
  );
}
const plain = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

/* --------------------------------------------- a text nothing is chosen from yet */

function About({ source, all, head, open }: { source: LawSource; all: Chapter[]; head: React.RefObject<HTMLHeadingElement>; open: (ref: string) => void }) {
  const main = useIssuer((d) => d?.offer?.platform === "MAINBOARD");
  const listed = useMemo(() => new Map(all.flatMap((c) => c.parts.flatMap((p) => p.provisions.map((x) => [x.ref, x.title] as const)))), [all]);
  const first = all[0]?.parts[0]?.provisions[0]?.ref;
  const begin = source.id.startsWith("icdr") ? BEGIN[main ? "main" : "sme"].filter((r) => listed.has(r)) : [];
  return (
    <article className="ui-card lr-card" aria-labelledby="law-title">
      <header className="lr-head">
        <h2 id="law-title" ref={head} tabIndex={-1}>{source.title}</h2>
        <Where source={source} about />
        <p className="lr-means">{MEANS[source.status]}</p>
        {source.page && <p className="lr-means"><a href={source.page} target="_blank" rel="noreferrer">Its page on SEBI&rsquo;s site<span className="sr-only"> (opens in a new tab)</span></a></p>}
      </header>
      {begin.length > 0 ? (
        <section className="lr-begin" aria-labelledby="law-begin">
          <h3 id="law-begin">{main ? "Where a main-board issue is regulated" : "Where an SME issue is regulated"}</h3>
          <ul>
            {begin.map((r) => <li key={r}><button type="button" className="lr-pick" onClick={() => open(r)}><b>{fullName(r)}</b><span>{listed.get(r)}</span></button></li>)}
            <li><button type="button" className="lr-pick" onClick={() => open("Schedule VI, Part A")}><b>Schedule VI, Part A</b><span>What the offer document has to say</span></button></li>
            {!main && <li><button type="button" className="lr-pick" onClick={() => open("Schedule VI, Part E")}><b>Schedule VI, Part E</b><span>What the abridged prospectus has to say</span></button></li>}
          </ul>
        </section>
      ) : first && <div className="lr-begin"><Button onClick={() => open(first)}>Read from the beginning</Button></div>}
    </article>
  );
}

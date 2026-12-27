"use client";
/* One box for one value of the company's data. What is typed goes into the draft after a short pause, on leaving the
   box, and when the box goes away. What cannot be right is said on leaving the box, and never gets into the draft,
   because the server would refuse the whole company for it. */
import React, { useEffect, useId, useRef, useState } from "react";
import { changeIssuer, useValue } from "@/lib/draft";
import { CHOICES } from "@/lib/fields";
import { choicesOf, isMoney, isWhole, kindOf, leastOf, mostOf, Place, takesText, wordsFor, wordsOf } from "@/lib/model";
import { dateFrom, fromMillion, inIndian, MoneyUnit, monthFrom, numberFrom, toMillion } from "@/lib/numbers";
import { valueAt, withValue, yearName, yearsOf } from "@/lib/paths";
import { Field, Select } from "../ui";
import { useMoneyUnit } from "./unit";

/** A person said this. `undefined` takes the answer back, null says "there is none". */
export const write = (path: string, value: any) =>
  changeIssuer((d) => (valueAt(d, path) === value ? d : withValue(d, path, value)));

/** What is wrong with a text, or the value it stands for. */
export type Read = { wrong: string } | { value: any };
interface Way { shown: string; read: (text: string, partly: boolean) => Read }

const same = (a: string | undefined, b: string) => a?.toLowerCase() === b.trim().toLowerCase();

/** How a value of this kind is written, and how what is typed is read. */
export function wayOf({ node, key }: Place, kind: string, value: any, unit: MoneyUnit): Way {
  if (kind === "date") return {
    shown: typeof value === "string" ? value : "",
    read: (t, partly) => partly ? { wrong: "This date is not complete." } : !t ? { value: undefined }
      : t < "1800" || t >= "2200" ? { wrong: "Check the year." } : { value: t },
  };
  if (kind === "number" || kind === "numberOrWord") {
    const money = isMoney(key), names = wordsFor(node), least = leastOf(node), most = mostOf(node);
    return {
      shown: typeof value === "number" ? inIndian(money ? fromMillion(value, unit) : value, 10) : typeof value === "string" ? CHOICES[value] ?? value : "",
      read: (t) => {
        const name = names.find((x) => same(x, t) || same(CHOICES[x], t));
        if (name) return { value: name };
        const n = numberFrom(t);
        if (n === null) return { value: undefined };
        if (n === undefined) return takesText(node) ? { value: t.trim() }
          : { wrong: names.length ? `Enter a number, or: ${names.map((x) => CHOICES[x] ?? x).join(", ")}.` : "This is not a number. Write it like 1,25,000 or 12.5." };
        if (isWhole(node) && !Number.isInteger(n)) return { wrong: "Enter a whole number." };
        if (least !== undefined && n < least) return { wrong: `Enter ${least} or more.` };
        if (most !== undefined && n > most) return { wrong: `Enter ${most} or less.` };
        return { value: money ? toMillion(n, unit) : n };
      },
    };
  }
  return {
    shown: typeof value === "string" ? value : value === undefined || value === null ? "" : String(value),
    read: (t) => {
      const text = t.trim();
      if (!text) return { value: undefined };
      const words = wordsOf(key), month = words.month ? monthFrom(text) : undefined;
      if (words.month) return month ? { value: month } : { wrong: words.form! };
      if (node.maxLength && text.length > node.maxLength) return { wrong: `This is ${text.length} characters long. There is room for ${node.maxLength}.` };
      if (!node.pattern || new RegExp(node.pattern, "u").test(text)) return { value: text };
      const tidy = text.toUpperCase().replace(/[\s-]/g, "");
      return new RegExp(node.pattern, "u").test(tidy) ? { value: tidy } : { wrong: words.form ?? "Check this: it does not have the usual form." };
    },
  };
}

/** The years of the accounts to choose from, by the names people know. */
const yearChoices = (issuer: any) => yearsOf(issuer).map((p) => ({ value: p.periodId as string, label: yearName(p.periodId, issuer) }));

/** What a cell of a spreadsheet stands for here. */
export function readCell(place: Place, text: string, unit: MoneyUnit, issuer: any): Read {
  const kind = kindOf(place), t = text.trim(), is = (x: string | undefined) => same(x, t);
  if (kind === "yesno") return /^(y|yes|true|✓|✔)$/i.test(t) ? { value: true } : /^(n|no|false|✗)$/i.test(t) ? { value: false } : { wrong: "Yes or No" };
  if (kind === "choice") {
    const years = wordsOf(place.key).years, choices = years ? yearChoices(issuer) : choicesOf(place);
    const between = years ? /^(?:FY|Fiscal)?\s*(\d{4})\s*[-–/]\s*(\d{4}|\d{2})$/i.exec(t) : null;               // 2024-25 ends in 2025
    const found = choices.find((c) => is(c.value) || is(c.label) || (between && c.value === `FY${Number(between[1]) + 1}`));
    return found ? { value: found.value } : { wrong: "one of the choices" };
  }
  if (kind === "date") { const day = dateFrom(t); return day ? { value: day } : { wrong: "a date" }; }
  return wayOf(place, kind, undefined, unit).read(t, false);
}

/** What a box looks like and says, whatever it is for. */
interface Looks {
  id: string;
  /** The ids of the lines that explain it or say what is wrong. */
  about?: string;
  /** Its name, where no label belongs to it: in a table. */
  name?: string;
  problem: string; setProblem: (p: string) => void;
}

/** A box somebody types into. `take` gets what the text stands for, `undefined` when it was emptied. */
export function TypedBox({ way, take, kind = "text", id, about, name, problem, setProblem, long, eg, names }: Looks & {
  way: Way; take: (value: any) => void; kind?: string; long?: boolean; eg?: string; names?: string[];
}) {
  const [typed, setTyped] = useState<string | null>(null);          // null: nobody is typing, the draft's value is shown
  const waiting = useRef<{ text: string; partly: boolean; timer: ReturnType<typeof setTimeout> } | null>(null);
  const latest = useRef({ way, take });
  useEffect(() => { latest.current = { way, take }; });

  /** What was typed goes into the draft if it can be read. */
  const hand = useRef(() => {
    const w = waiting.current;
    if (!w) return;
    clearTimeout(w.timer);
    waiting.current = null;
    const got = latest.current.way.read(w.text, w.partly);
    if ("value" in got) latest.current.take(got.value);
  });
  useEffect(() => { const last = hand.current; return () => last(); }, []);

  const change = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const text = e.target.value, partly = !!e.target.validity.badInput;
    setTyped(text);
    clearTimeout(waiting.current?.timer);
    waiting.current = { text, partly, timer: setTimeout(hand.current, 400) };
    if (problem && "value" in way.read(text, partly)) setProblem("");
  };
  /** Leaving the box: the value is written the usual way, or the box says what is wrong and keeps the text. */
  const leave = (e: { currentTarget: HTMLInputElement | HTMLTextAreaElement }) => {
    const partly = !!e.currentTarget.validity.badInput;
    if (typed === null && !partly) return;
    const got = way.read(typed ?? "", partly);
    hand.current();
    if ("wrong" in got) return setProblem(got.wrong);
    setTyped(null);
    setProblem("");
  };

  const date = kind === "date";
  const shared = {
    id, value: typed ?? way.shown, onChange: change, onBlur: leave, placeholder: eg && !date ? `e.g. ${eg}` : undefined,
    "aria-label": name, "aria-describedby": about, "aria-invalid": problem ? true : undefined,
    className: `ui-input${problem ? " is-invalid" : ""}${kind.startsWith("number") ? " is-number" : ""}`,
  };
  if (long) return <textarea {...shared} rows={Math.min(14, Math.max(2, Math.ceil(shared.value.length / 90)))} />;
  return (
    <>
      <input {...shared} type={date ? "date" : "text"} inputMode={kind === "number" ? "decimal" : undefined} autoComplete="off"
             min={date ? "1800-01-01" : undefined} max={date ? "2199-12-31" : undefined}
             list={names?.length ? `${id}-list` : undefined} onKeyDown={(e) => { if (e.key === "Enter") leave(e); }} />
      {!!names?.length && <datalist id={`${id}-list`}>{names.map((x) => <option key={x} value={x} />)}</datalist>}
    </>
  );
}

export interface BoxProps extends Looks {
  place: Place; path: string;
  /** Cannot be left empty. */
  needed?: boolean;
}

function Typed({ place, path, ...looks }: BoxProps) {
  const kind = kindOf(place), words = wordsOf(place.key), value = useValue(path), unit = useMoneyUnit();
  return <TypedBox {...looks} kind={kind} way={wayOf(place, kind, value, unit)} take={(v) => write(path, v)} eg={words.eg}
                   names={kind === "numberOrWord" ? wordsFor(place.node).map((x) => CHOICES[x] ?? x) : words.suggest}
                   long={!looks.name && kind === "text" && !!words.long} />;
}

function Choice({ place, path, id, about, name, needed }: BoxProps) {
  const value = useValue(path), yesno = kindOf(place) === "yesno", years = wordsOf(place.key).years, periods = useValue("financials.periods");
  const options = yesno ? [{ value: "yes", label: "Yes" }, { value: "no", label: "No" }] : years ? yearChoices({ financials: { periods } }) : choicesOf(place);
  const at = yesno ? (value === true ? "yes" : value === false ? "no" : "") : value ?? "";
  return (
    <Select id={id} value={at} aria-label={name} aria-describedby={about}
            onChange={(e) => { const v = e.target.value; write(path, !v ? undefined : yesno ? v === "yes" : v); }}>
      {(!needed || !at) && <option value="">{name ? "–" : "Choose…"}</option>}
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      {at && !options.some((o) => o.value === at) && <option value={at}>{years ? yearName(at) : at}</option>}
    </Select>
  );
}

/** Two answers, and the way back to "not answered". */
export function YesNo({ path, id, about, labelledBy }: { path: string; id: string; about?: string; labelledBy: string }) {
  const value = useValue(path);
  return (
    <span className="yn">
      <span className="yn-two" role="radiogroup" id={id} aria-labelledby={labelledBy} aria-describedby={about}>
        {[true, false].map((v) => (
          <label key={String(v)} className={value === v ? "is-on" : undefined}>
            <input type="radio" name={id} checked={value === v} onChange={() => write(path, v)} />{v ? "Yes" : "No"}
          </label>
        ))}
      </span>
      {(value === true || value === false) && <button type="button" className="lk" onClick={() => write(path, undefined)}>Clear</button>}
    </span>
  );
}

/** The box that fits the place. Running text gets room; in a table everything stays on one line. */
export function Box(props: BoxProps) {
  const kind = kindOf(props.place);
  return kind === "choice" || kind === "yesno" ? <Choice {...props} /> : <Typed {...props} />;
}

const PLAIN: Record<"text" | "date", Place> = { text: { node: { type: "string" }, key: "", base: "" }, date: { node: { type: "string", format: "date" }, key: "", base: "" } };
/** A field that is not part of the data model's form: something about a paper, or the name of who signs. */
export function PlainField({ label, value, take, kind = "text", hint, eg, long, names }: {
  label: string; value: string | null | undefined; take: (v: string | undefined) => void; kind?: "text" | "date"; hint?: string; eg?: string; long?: boolean; names?: string[];
}) {
  const id = useId(), [problem, setProblem] = useState("");
  return (
    <Field label={label} hint={hint} error={problem} htmlFor={id}>
      <TypedBox id={id} kind={kind} way={wayOf(PLAIN[kind], kind, value, "lakh")} take={take} eg={eg} long={long} names={names}
                about={problem ? `${id}-error` : hint ? `${id}-hint` : undefined} problem={problem} setProblem={setProblem} />
    </Field>
  );
}

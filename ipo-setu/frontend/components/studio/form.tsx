"use client";
/* The form for the company's data, built from the server's data model, so that every field can be filled in, seen and
   corrected. What a field is called and when it is asked stands in lib/fields; what may stand in it, in the model. */
import React, { createContext, useContext, useEffect, useId, useMemo, useRef, useState } from "react";
import { changeIssuer, useIssuer, useNote, useValue } from "@/lib/draft";
import { FIELDS, Words } from "@/lib/fields";
import { an, calledAt, entryName } from "@/lib/humanise";
import { below, choicesOf, isMoney, isRequired, isSingle, kindOf, Place, placeOf, wordsOf } from "@/lib/model";
import { cellsFrom, fromMillion, inIndian, monthPlace, monthsUntil, MoneyUnit } from "@/lib/numbers";
import { isEmpty, Kept, kept, Origin, putBack, Removed, steps, valueAt, withEntry, withoutEntry, withValue, written, yearName, yearsOf } from "@/lib/paths";
import { useViewer } from "../files/PageViewer";
import { Button } from "../ui";
import { Box, readCell, write, YesNo } from "./boxes";
import { useMoneyUnit } from "./unit";
import "./studio.css";

const cx = (...v: (string | false | null | undefined)[]) => v.filter(Boolean).join(" ");
const upper = (s: string) => s && s[0].toUpperCase() + s.slice(1);

export interface FormContext {
  schema: any;
  /** The places some check asks for, with `[*]` for any entry. They are marked in the form. */
  asked?: Set<string>;
  /** Leads to the step where the years of the accounts are entered. */
  toYears?: () => void;
}
const Form = createContext<FormContext>({ schema: null });
export const FormProvider = Form.Provider;
const useSchema = () => useContext(Form).schema;

/* ----------------------------------------------------------- one line below */

/** Where the value was read, one click from the page itself. Nothing for what a person typed. */
export function From({ note, short }: { note?: Origin; short?: boolean }) {
  const open = useViewer();
  if (note?.source !== "upload" || !note.documentRef || !note.page) return null;
  const at = { doc: note.documentRef, name: note.document ?? "the file", page: note.page, quote: note.quote };
  return (
    <button type="button" className="lk fe-from" onClick={() => open(at)} aria-label={short ? `From ${at.name}, page ${at.page}` : undefined}>
      {short ? `p. ${at.page}` : `From ${at.name}, page ${at.page}`}
    </button>
  );
}

/** 5,200 lakh in words, because a zero too many is easy to miss: "= ₹52 crore". */
function sizeOf(mn: any, unit: MoneyUnit): string {
  if (typeof mn !== "number" || !mn) return "";
  const crore = Math.abs(mn) >= 10, other: MoneyUnit = crore ? "crore" : "lakh";
  return other === unit ? "" : `= ₹${inIndian(fromMillion(mn, other), 4)} ${other}`;
}

/** "There is none" was said. It can be taken back. */
function NoneSaid({ words, path, focus }: { words: Words; path: string; focus: boolean }) {
  const back = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (focus) back.current?.focus(); }, [focus]);
  return (
    <p className="fe-none">
      <span aria-hidden>✓ </span>{words.none}{" "}
      <button ref={back} type="button" className="lk" aria-label={`Change: ${words.label}`} onClick={() => write(path, undefined)}>Change</button>
    </p>
  );
}

/* -------------------------------------------------------------- one field */

const useAskedFor = (path: string): boolean => {
  const { asked } = useContext(Form);
  return !!asked && (asked.has(path) || asked.has(path.replace(/\[[^\]]*\]/g, "[*]")));
};
/** A check asks for this and nothing stands here yet. */
function AskedFor({ path }: { path: string }) {
  const asked = useAskedFor(path), empty = useIssuer((d) => isEmpty(valueAt(d, path)) && valueAt(d, path) !== null);
  return asked && empty ? <span className="fe-asked">Needed</span> : null;
}

/** Which of some fields are questions with their answer beside them: long ones, and the ones next to those, so that
 *  the answers to questions below each other stand in one column. */
function besides(places: Place[]): boolean[] {
  const asks = places.map((p) => kindOf(p) === "yesno");
  return places.map((_, i) => {
    let a = i, b = i;
    while (asks[a - 1]) a--;
    while (asks[b + 1]) b++;
    return asks[i] && (b - a > 1 || places.slice(a, b + 1).some((p) => wordsOf(p.key).label.length > 44));
  });
}

/** One value with its name, what to write there, what is wrong with it, and where it comes from. */
function Single({ place, path, label, beside }: { place: Place; path: string; label?: string; beside?: boolean }) {
  const schema = useSchema(), id = useId(), unit = useMoneyUnit();
  const words = wordsOf(place.key), kind = kindOf(place), money = isMoney(place.key);
  const value = useValue(path), note = useNote(path);
  const [problem, setProblem] = useState("");
  const [saidNone, setSaidNone] = useState(false);
  const none = words.none && value === null;
  const foot = `${id}-foot`, name = `${label ?? words.label}${money ? `, ₹ ${unit}` : ""}`;
  const size = money ? sizeOf(value, unit) : "";
  const wide = beside || (kind === "text" && !!words.long);
  const said = problem || words.hint || size || (note?.source === "upload");
  return (
    <div className={cx("uf", wide && "is-wide", beside && "is-question")}>
      {kind === "yesno" || none
        ? <span className="uf-label" id={`${id}-name`}>{name} <AskedFor path={path} /></span>
        : <label className="uf-label" htmlFor={id}>{name} <AskedFor path={path} /></label>}
      <div className="uf-box">
        {none ? <NoneSaid words={words} path={path} focus={saidNone} />
          : kind === "yesno" ? <YesNo path={path} id={id} labelledBy={`${id}-name`} about={said ? foot : undefined} />
          : <Box place={place} path={path} id={id} about={said ? foot : undefined} needed={isRequired(schema, path)} problem={problem} setProblem={setProblem} />}
        {words.none && value === undefined && (
          <button type="button" className="lk fe-nonebtn" onClick={() => { setSaidNone(true); write(path, null); }}>{words.none}</button>
        )}
      </div>
      <div className="uf-foot" id={foot}>
        {problem ? <p className="uf-error" role="alert"><span aria-hidden>⚠ </span>{problem}</p>
          : <>
            {size && <p className="uf-hint fe-size">{size}</p>}
            {words.hint && !none && <p className="uf-hint">{words.hint}</p>}
            <From note={note} />
          </>}
      </div>
    </div>
  );
}

/** Several of a fixed list of things. Ticking none of them is an answer only through its own button. */
function Several({ place, path }: { place: Place; path: string }) {
  const words = wordsOf(place.key), value = useValue(path), id = useId();
  const [saidNone, setSaidNone] = useState(false);
  const chosen: string[] = Array.isArray(value) ? value : [];
  const flip = (v: string) => write(path, chosen.includes(v) ? (chosen.length > 1 ? chosen.filter((x) => x !== v) : undefined) : [...chosen, v]);
  const none = Array.isArray(value) && !value.length && words.none;
  return (
    <fieldset className="fe-block" aria-describedby={words.hint ? `${id}-hint` : undefined}>
      <legend className="fe-title">{words.label} <AskedFor path={path} /></legend>
      {words.hint && <p className="uf-hint" id={`${id}-hint`}>{words.hint}</p>}
      {none ? <NoneSaid words={words} path={path} focus={saidNone} /> : (
        <>
          <div className="fe-ticks">
            {choicesOf(place).map((o) => (
              <label key={o.value}><input type="checkbox" checked={chosen.includes(o.value)} onChange={() => flip(o.value)} />{o.label}</label>
            ))}
          </div>
          {words.none && !chosen.length && <button type="button" className="lk" onClick={() => { setSaidNone(true); write(path, []); }}>{words.none}</button>}
        </>
      )}
    </fieldset>
  );
}

/* ------------------------------------------------------------- list of things */

/** Numbers for the entries that stay with them when others come and go, so that open ones stay open. */
function useNumbers(n: number) {
  const [kept, setKept] = useState<number[]>([]);
  const next = Math.max(-1, ...kept) + 1;
  const all = Array.from({ length: n }, (_, i) => kept[i] ?? next + i - Math.min(kept.length, n));
  const fresh = Math.max(-1, ...all) + 1;
  return {
    all, fresh,
    drop: (i: number) => setKept(all.filter((_, k) => k !== i)),
    put: (i: number) => setKept([...all.slice(0, i), fresh, ...all.slice(i)]),
  };
}

function List({ place, path, title = true }: { place: Place; path: string; title?: boolean }) {
  const schema = useSchema();
  const words = wordsOf(place.key), one = words.one ?? "entry", value = useValue(path), note = useNote(path);
  const rows: any[] = Array.isArray(value) ? value : [];
  const entry = below(schema, place, 0)!, lines = kindOf(place) === "texts", table = !!words.table;
  const numbers = useNumbers(rows.length);
  const [open, setOpen] = useState<Set<number>>(new Set());
  const [added, setAdded] = useState(-1);
  const [gone, setGone] = useState<{ name: string; what: Removed } | null>(null);
  const [came, setCame] = useState<{ said: string; wrong: string[]; before: Kept } | null>(null);
  const [saidNone, setSaidNone] = useState(false);
  const unit = useMoneyUnit(), undo = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (gone) undo.current?.focus(); }, [gone]);

  const most: number | undefined = place.node.maxItems, full = most !== undefined && rows.length >= most;
  const flip = (n: number) => setOpen((o) => { const next = new Set(o); if (!next.delete(n)) next.add(n); return next; });
  const add = () => {
    setAdded(numbers.fresh);
    setOpen((o) => new Set(o).add(numbers.fresh));
    setGone(null); setCame(null);
    changeIssuer((d) => withValue(d, [...steps(path), rows.length], lines ? "" : {}));
  };
  const remove = (i: number) => {
    const name = entryName(place.key, rows[i], i);
    let what: Removed | undefined;
    changeIssuer((d) => { const got = withoutEntry(d, path, i); what = got.removed; return got.data; });
    if (!what) return;
    numbers.drop(i);
    setCame(null);
    setGone({ name, what });
  };
  const back = () => {
    if (!gone) return;
    const { what } = gone;
    changeIssuer((d) => withEntry(d, what));
    numbers.put(Math.min(what.at, rows.length));
    setGone(null);
  };

  /** Many entries at once: they can be taken back together. */
  const change = (edit: (d: any) => { data: any; said: string; wrong?: string[] } | null) => changeIssuer((d) => {
    const got = edit(d);
    if (!got) return d;
    setGone(null);
    setCame({ said: got.said, wrong: got.wrong ?? [], before: kept(d, path) });
    return got.data;
  });
  const paste = (grid: string[][], top: number, left: number) => change((d) => pasted(d, path, partsOf(schema, entry), grid, top, left, unit, most));

  const id = useId(), none = words.none && Array.isArray(value) && !value.length;
  return (
    <div className="fe-block" role="group" aria-labelledby={`${id}-title`}>
      <p className={title ? "fe-title" : "sr-only"} id={`${id}-title`}>{words.label}{rows.length > 0 && <span className="fe-count"> {rows.length}</span>} <AskedFor path={path} /></p>
      {words.hint && !none && <p className="uf-hint">{words.hint}</p>}
      <From note={note} />
      {none ? <NoneSaid words={words} path={path} focus={saidNone} />
        : !rows.length ? null
        : lines ? (
          <ul className="fe-lines">
            {rows.map((_, i) => <Line key={numbers.all[i]} place={entry} list={place} path={`${path}[${i}]`} i={i} focus={numbers.all[i] === added} onRemove={() => remove(i)} />)}
          </ul>
        ) : table ? <Table place={entry} path={path} rows={rows} numbers={numbers.all} added={added} list={place.key} onRemove={remove} onPaste={paste} />
        : (
          <ul className="fe-cards">
            {rows.map((r, i) => (
              <Card key={numbers.all[i]} place={entry} path={`${path}[${i}]`} name={entryName(place.key, r, i)} open={open.has(numbers.all[i])}
                    focus={numbers.all[i] === added} onFlip={() => flip(numbers.all[i])} onRemove={() => remove(i)} />
            ))}
          </ul>
        )}
      {gone && (
        <p className="fe-gone" role="status">Removed “{gone.name}”. <button ref={undo} type="button" className="lk" onClick={back}>Undo</button></p>
      )}
      {came && (
        <div className="fe-gone" role="status">
          {came.said} <button type="button" className="lk" onClick={() => { changeIssuer((d) => putBack(d, came.before)); setCame(null); }}>Undo</button>
          {came.wrong.length > 0 && <p className="uf-error">Left out: {came.wrong.slice(0, 6).join("; ")}{came.wrong.length > 6 && `; and ${came.wrong.length - 6} more`}.</p>}
        </div>
      )}
      {!none && (
        <p className="fe-add">
          <Button size="sm" onClick={add} disabled={full}>{rows.length ? `Add another ${one}` : `Add ${an(one)}`}</Button>
          {full && <span className="uf-hint">There is room for {most}.</span>}
          {words.months && <Months rows={rows} onAdd={(year, months) => change((d) => withMonths(d, path, year, months))} />}
          {table && rows.length > 0 && <span className="uf-hint">Or copy the rows in Excel and paste them into the first box.</span>}
          {words.none && !rows.length && <button type="button" className="lk" onClick={() => { setSaidNone(true); setGone(null); write(path, []); }}>{words.none}</button>}
        </p>
      )}
    </div>
  );
}

/** All months of a year at once. Only their names: what was paid in them stays open. */
function Months({ rows, onAdd }: { rows: any[]; onAdd: (year: any, months: string[]) => void }) {
  const periods = useValue("financials.periods");
  const have = new Set(rows.map((r) => monthPlace(r?.month)));
  return yearsOf({ financials: { periods } }).map((year) => ({ year, months: monthsUntil(year.endDate).filter((m) => !have.has(monthPlace(m))) }))
    .filter(({ months }) => months.length > 0)
    .map(({ year, months }) => (
      <button key={year.periodId} type="button" className="lk" onClick={() => onAdd(year, months)}>
        Add the {months.length === 1 ? "month" : `${months.length} months`}{have.size && months.length < 12 ? " missing" : ""} of {yearName(year.periodId, { financials: { periods } })}
      </button>
    ));
}
function withMonths(data: any, path: string, year: any, months: string[]) {
  const rows = [...(valueAt(data, path) ?? []), ...months.map((month) => ({ period: year.periodId, month }))];
  if (rows.every((r) => !Number.isNaN(monthPlace(r?.month)))) rows.sort((a, b) => monthPlace(a.month) - monthPlace(b.month));
  return { data: withValue(data, path, rows), said: `Added ${months.length === 1 ? months[0] : `${months.length} months`}. Enter what was paid.` };
}

/** The data with a block of cells from a spreadsheet in it, starting at one row and column of a table. An empty cell
 *  changes nothing, and what cannot be read is named and left out. Every row stays in its line: a figure that moved up
 *  by one would stand under the wrong month. */
function pasted(data: any, path: string, columns: Part[], grid: string[][], top: number, left: number, unit: MoneyUnit, most = Infinity) {
  const read = (row: string[]) => row.map((text, k) => { const at = columns[left + k]?.place; return !text.trim() || !at ? null : readCell(at, text, unit, data); });
  const [first, second] = [read(grid[0]), read(grid[1] ?? [])];
  // Headings that were copied along: the names of the columns, or words where the next row has figures.
  const heads = grid[0].every((t, k) => columns[left + k] && t.trim().toLowerCase() === wordsOf(columns[left + k].place.key).label.toLowerCase())
    || (first.some((c, k) => c && "wrong" in c && second[k] && "value" in second[k]!) && !first.some((c, k) => c && "value" in c && !takesAny(columns[left + k].place)));
  const have = valueAt(data, path)?.length ?? 0, wrong: string[] = [];
  let next = data, at = top, n = 0, over = 0;
  grid.forEach((row, i) => {
    if (heads && !i) return;
    const got = read(row), some = got.some((c) => c && "value" in c), free = at >= have;
    if (at >= most) { over += some ? 1 : 0; return; }
    got.forEach((c, k) => { if (c && "wrong" in c) wrong.push(`“${row[k].trim().slice(0, 30)}” (${wordsOf(columns[left + k].place.key).label}, copied row ${i + 1})`); });
    if (!some && free && row.length > 1) return;                    // an empty line below the rows that are there
    if (some) got.forEach((c, k) => { if (c && "value" in c) next = withValue(next, [...steps(path), at, columns[left + k].name], c.value); });
    else if (free) next = withValue(next, [...steps(path), at], {});
    n += some ? 1 : 0;
    at++;
  });
  if (over) wrong.push(`${over} ${over === 1 ? "row" : "rows"}, because there is room for ${most}`);
  return n || wrong.length ? { data: next, said: n ? `Pasted ${n} ${n === 1 ? "row" : "rows"}.` : "Nothing was pasted.", wrong } : null;
}
const takesAny = (place: Place) => kindOf(place) === "text" && !wordsOf(place.key).month;

/** Puts the cursor into the first box of what was just added. */
function useFocusFirst<T extends HTMLElement>(wanted: boolean) {
  const at = useRef<T>(null);
  useEffect(() => { if (wanted) at.current?.querySelector<HTMLElement>("input, select, textarea")?.focus(); }, [wanted]);
  return at;
}

function Line({ place, list, path, i, focus, onRemove }: { place: Place; list: Place; path: string; i: number; focus: boolean; onRemove: () => void }) {
  const words = wordsOf(list.key), id = useId(), at = useFocusFirst<HTMLLIElement>(focus);
  const [problem, setProblem] = useState("");
  const name = `${upper(words.one ?? "entry")} ${i + 1}`;
  // A line has no words of its own: the list says whether it is running text.
  const own: Place = { ...place, key: list.key };
  return (
    <li ref={at}>
      <label className="sr-only" htmlFor={id}>{name}</label>
      <div><Box place={own} path={path} id={id} problem={problem} setProblem={setProblem} />{problem && <p className="uf-error" role="alert">{problem}</p>}</div>
      <button type="button" className="lk fe-remove" onClick={onRemove} aria-label={`Remove ${name.toLowerCase()}`}>Remove</button>
    </li>
  );
}

function Card({ place, path, name, open, focus, onFlip, onRemove }: {
  place: Place; path: string; name: string; open: boolean; focus: boolean; onFlip: () => void; onRemove: () => void;
}) {
  const id = useId(), at = useFocusFirst<HTMLDivElement>(focus), note = useNote(path);
  return (
    <li className={cx("fe-card", open && "is-open")}>
      <div className="fe-cardhead">
        <button type="button" className="fe-name" aria-expanded={open} aria-controls={open ? id : undefined} onClick={onFlip}><span className="fe-arrow" aria-hidden>▸</span><span>{name}</span></button>
        <button type="button" className="lk fe-remove" onClick={onRemove} aria-label={`Remove ${name}`}>Remove</button>
      </div>
      {open && <div id={id} ref={at} className="fe-cardbody"><From note={note} /><Group place={place} path={path} /></div>}
    </li>
  );
}

function Table({ place, path, rows, numbers, added, list, onRemove, onPaste }: {
  place: Place; path: string; rows: any[]; numbers: number[]; added: number; list: string; onRemove: (i: number) => void;
  onPaste: (grid: string[][], top: number, left: number) => void;
}) {
  const schema = useSchema(), unit = useMoneyUnit(), id = useId();
  const columns = partsOf(schema, place);
  const at = useRef<HTMLTableRowElement>(null);
  useEffect(() => { at.current?.querySelector<HTMLElement>("input, select")?.focus(); }, [added]);
  /** Several cells of a spreadsheet go into the cells from here on. A single one is a matter of its box. */
  const paste = (e: React.ClipboardEvent<HTMLDivElement>) => {
    const cell = (e.target as HTMLElement).closest("td"), row = cell?.closest("tr"), grid = cellsFrom(e.clipboardData.getData("text/plain"));
    if (!cell || !row || (grid.length < 2 && grid[0].length < 2)) return;
    e.preventDefault();
    onPaste(grid, row.sectionRowIndex, cell.cellIndex);
  };
  return (
    <div className="scrollbox fe-table" tabIndex={0} role="group" aria-label={wordsOf(list).label} onPaste={paste}>
      <table className="data">
        <thead><tr>
          {columns.map(({ name, place: c }) => {
            const words = wordsOf(c.key);
            return <th key={name} scope="col">{words.label}{isMoney(c.key) && `, ₹ ${unit}`}{words.hint && <small id={`${id}-${name}`}>{words.hint}</small>}</th>;
          })}
          <th><span className="sr-only">Remove</span></th>
        </tr></thead>
        <tbody>
          {rows.map((r, i) => {
            const called = entryName(list, r, i);
            return (
              <tr key={numbers[i]} ref={numbers[i] === added ? at : undefined}>
                {columns.map(({ name, place: c }) => (
                  <Cell key={name} place={c} path={`${path}[${i}].${name}`} name={`${wordsOf(c.key).label}, ${called}`} about={wordsOf(c.key).hint ? `${id}-${name}` : undefined} />
                ))}
                <td><button type="button" className="lk fe-remove" onClick={() => onRemove(i)} aria-label={`Remove ${called}`}>Remove</button></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** A box in a table: its row and column say what it is. */
export function Cell({ place, path, name, about }: { place: Place; path: string; name: string; about?: string }) {
  const id = useId(), note = useNote(path);
  const [problem, setProblem] = useState("");
  return (
    <td className={`k-${kindOf(place)}`}>
      <Box place={place} path={path} id={id} name={name} about={cx(about, problem && `${id}-wrong`) || undefined} problem={problem} setProblem={setProblem} />
      <From note={note} short />
      {problem && <p className="uf-error" id={`${id}-wrong`} role="alert">{problem}</p>}
    </td>
  );
}

/* ------------------------------------------------------- by year, or by line */

const yearNow = () => {
  const [y, m] = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit" }).format(new Date()).split("-").map(Number);
  return m >= 4 ? y + 1 : y;
};

function ByKey({ place, path }: { place: Place; path: string }) {
  const { schema, toYears } = useContext(Form);
  const words = wordsOf(place.key), value = useValue(path), note = useNote(path), periods = useValue("financials.periods");
  const [extra, setExtra] = useState<string[]>([]);
  const ids = useMemo(() => {
    const own = Object.keys(value ?? {});
    const wanted = place.key === "financials.mdnaNotes" ? []
      : words.ahead ? Array.from({ length: 4 }, (_, i) => `FY${yearNow() + i}`)
      : yearsOf({ financials: { periods } }).map((p) => p.periodId as string);
    return [...new Set([...wanted, ...own, ...extra])];
  }, [value, periods, place.key, words.ahead, extra]);
  const inner = below(schema, place, "any")!, single = isSingle(kindOf(inner)), lines = place.key === "financials.mdnaNotes";
  return (
    <div className="fe-block" role="group" aria-label={words.label}>
      <p className="fe-title">{words.label}{isMoney(place.key) && <UnitNote />} <AskedFor path={path} /></p>
      {words.hint && <p className="uf-hint">{words.hint}</p>}
      <From note={note} />
      {!ids.length && !lines && (
        <p className="fe-hollow">This is asked for each year of your accounts, and there are none yet. {toYears && <button type="button" className="lk" onClick={toYears}>Enter the years</button>}</p>
      )}
      {single
        ? <div className={lines ? "fe-stack" : "fe-years"}>{ids.map((k) => <Single key={k} place={named(inner, place)} path={written([...steps(path), k])} label={lines ? k : yearName(k, { financials: { periods } })} />)}</div>
        : ids.map((k) => (
          <fieldset key={k} className="fe-year"><legend>{yearName(k, { financials: { periods } })}</legend><Group place={inner} path={written([...steps(path), k])} /></fieldset>
        ))}
      {lines && <NewLine have={ids} onAdd={(line) => setExtra([...extra, line])} />}
    </div>
  );
}
/** The value of one year has the words of the map it stands in, without its hint, which is said once above. */
const named = (inner: Place, map: Place): Place => ({ ...inner, key: `${map.key}.*` });
const UnitNote = () => <>, ₹ {useMoneyUnit()}</>;

/** A line of the accounts somebody wants to explain, chosen from the statement of profit and loss. */
function NewLine({ have, onAdd }: { have: string[]; onAdd: (line: string) => void }) {
  const id = useId(), [text, setText] = useState("");
  const rows = useValue("financials.statements.profitAndLoss.rows");
  const known: string[] = [...new Set<string>((rows ?? []).map((r: any) => r?.particulars).filter((x: any) => typeof x === "string" && x))].filter((x) => !have.includes(x));
  const add = () => { const t = text.replace(/[[\]]/g, "").trim(); if (t && !have.includes(t)) onAdd(t); setText(""); };
  return (
    <div className="fe-newline">
      <label className="uf-label" htmlFor={id}>Explain another line</label>
      <input id={id} className="ui-input" list={`${id}-list`} value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Employee benefits expense"
             onKeyDown={(e) => { if (e.key === "Enter") add(); }} />
      <datalist id={`${id}-list`}>{known.map((x) => <option key={x} value={x} />)}</datalist>
      <Button size="sm" onClick={add} disabled={!text.trim()}>Add</Button>
    </div>
  );
}

/* ------------------------------------------------------------- groups */

const ORDER = new Map(Object.keys(FIELDS).map((k, i) => [k, i]));
interface Part { name: string; place: Place }

/** What a group consists of, in the order of lib/fields, without what is entered elsewhere. */
export function partsOf(schema: any, place: Place): Part[] {
  const at = (p: Part) => ORDER.get(`${place.base}.${p.name}`) ?? 1e6;
  return Object.keys(place.node.properties ?? {}).map((name) => ({ name, place: below(schema, place, name)! }))
    .filter((p) => !wordsOf(p.place.key).elsewhere).sort((a, b) => at(a) - at(b));
}

/** The fields of a group: single values side by side, lists and groups below each other. */
export function Group({ place, path }: { place: Place; path: string }) {
  const schema = useSchema();
  const parts = useMemo(() => partsOf(schema, place), [schema, place]);
  // Values that belong together stay together: a run of single values makes one grid.
  const runs: Part[][] = [];
  for (const p of parts) {
    const single = isSingle(kindOf(p.place)), last = runs[runs.length - 1];
    if (single && last && isSingle(kindOf(last[0].place))) last.push(p); else runs.push([p]);
  }
  return (
    <>
      {runs.map((run) => isSingle(kindOf(run[0].place))
        ? <Row key={run[0].name} run={run} group={path} />
        : <Part key={run[0].name} {...run[0]} group={path} />)}
    </>
  );
}

function Row({ run, group }: { run: Part[]; group: string }) {
  const beside = besides(run.map((p) => p.place));
  return <div className="fe-grid">{run.map((p, i) => <Part key={p.name} {...p} group={group} beside={beside[i]} />)}</div>;
}

/** Shown when it is asked in this case, and always when something stands in it. */
function Part({ name, place, group, beside }: Part & { group: string; beside?: boolean }) {
  const path = `${group}.${name}`, { when } = wordsOf(place.key);
  const shown = useIssuer((d) => !when || !isEmpty(valueAt(d, path)) || when(valueAt(d, group), d, group));
  return shown ? <FieldAt place={place} path={path} beside={beside} /> : null;
}

/** The same for a place outside its group. */
export function PartAt({ path }: { path: string }) {
  const schema = useSchema(), cut = path.lastIndexOf(".");
  return <Part name={path.slice(cut + 1)} group={path.slice(0, cut)} place={placeOf(schema, path)!} />;
}

/** The right editor for a place, whatever stands there. */
export function FieldAt({ place, path, bare, beside }: { place: Place; path: string; bare?: boolean; beside?: boolean }) {
  const kind = kindOf(place), id = useId(), note = useNote(path);
  if (isSingle(kind)) return <Single place={place} path={path} beside={beside} />;
  if (kind === "choices") return <Several place={place} path={path} />;
  if (kind === "texts" || kind === "entries") return <List place={place} path={path} />;
  if (kind === "byKey") return <ByKey place={place} path={path} />;
  if (bare) return <><From note={note} /><Group place={place} path={path} /></>;
  const words = wordsOf(place.key);
  return (
    <div className="fe-block" role="group" aria-labelledby={id}>
      <p className="fe-title" id={id}>{words.label} <AskedFor path={path} /></p>
      {words.hint && <p className="uf-hint">{words.hint}</p>}
      <From note={note} />
      <Group place={place} path={path} />
    </div>
  );
}

/* --------------------------------------------------- the fields of a question */

/** Editors for some places, under the name of what they belong to: "Ravi Shah", "Fiscal 2025", "Registrar to the issue". */
export function Fields({ paths }: { paths: string[] }) {
  const schema = useSchema();
  const issuer = useIssuer((d) => d);
  const groups = new Map<string, string[]>();
  for (const path of paths) {
    const p = steps(path), above = written(p.slice(0, -1));
    const key = p.length > 2 && isSingle(kindOf(placeOf(schema, path) ?? { node: {}, key: "", base: "" })) ? above : "";
    groups.set(key, [...(groups.get(key) ?? []), path]);
  }
  return (
    <div className="fe-fields">
      {[...groups].map(([above, own]) => {
        const at = above ? calledAt(above, issuer) : null, name = at && (at.of.length ? at.of.join(", ") : at.label);
        const singles = own.filter((p) => isSingle(kindOf(placeOf(schema, p)!))), rest = own.filter((p) => !singles.includes(p));
        const beside = besides(singles.map((p) => placeOf(schema, p)!));
        return (
          <div key={above || "own"} role={name ? "group" : undefined} aria-label={name ?? undefined}>
            {name && <p className="fe-title">{name}</p>}
            {singles.length > 0 && <div className="fe-grid">{singles.map((p, i) => <FieldAt key={p} place={placeOf(schema, p)!} path={p} beside={beside[i]} />)}</div>}
            {rest.map((p) => <Whole key={p} path={p} issuer={issuer} />)}
          </div>
        );
      })}
    </div>
  );
}

/** A list, a group or one entry of a list, opened by itself. An entry needs its name above it. */
function Whole({ path, issuer }: { path: string; issuer: any }) {
  const schema = useSchema(), place = placeOf(schema, path)!, p = steps(path);
  const at = calledAt(path, issuer), entry = typeof p[p.length - 1] === "number";
  if (!entry) return <FieldAt place={place} path={path} />;
  return (
    <div className="fe-block" role="group" aria-label={at.of[at.of.length - 1]}>
      <p className="fe-title">{at.of[at.of.length - 1]}</p>
      <FieldAt place={place} path={path} bare />
    </div>
  );
}


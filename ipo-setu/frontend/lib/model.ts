/* The server's data model (its JSON Schema) as the forms need it: what a place holds, how to ask for it, and
   what may stand there. */
import { CHOICES, FIELDS, OWN_SCREEN, Words } from "./fields";
import { guess } from "./humanise";
import { call } from "./http";
import { steps, valueAt, written } from "./paths";

/** One place in the data model. `$ref`s are followed. `key` is where its words stand in lib/fields, `base` where
 *  those of its parts begin: an address is called the same wherever it stands. */
export interface Place { node: any; key: string; base: string }

let asked: Promise<any> | undefined;
/** The data model, asked for once. A failed attempt is not kept. */
export const loadSchema = (): Promise<any> =>
  (asked ??= call<any>("/api/schema").catch((e) => { asked = undefined; throw e; }));

function follow(schema: any, node: any, key: string, base = key): Place {
  while (node?.$ref) {
    base = String(node.$ref).split("/").pop()!;
    node = schema.$defs[base];
  }
  // "an address, or nothing": the one that is not nothing
  const real = (node?.oneOf ?? node?.anyOf)?.filter((n: any) => n.type !== "null");
  return real?.length === 1 ? follow(schema, real[0], key, base) : { node, key, base };
}

/** What belongs into one place below another: a field of a group, an entry of a list, a year of a map. */
export function below(schema: any, at: Place, step: string | number): Place | null {
  const { node, base } = at;
  if (node?.items) return follow(schema, node.items, `${base}[]`);
  if (node?.properties?.[step]) return follow(schema, node.properties[step], base ? `${base}.${step}` : String(step));
  if (node?.additionalProperties && typeof node.additionalProperties === "object") return follow(schema, node.additionalProperties, `${base}.*`);
  return null;
}

export const placeOf = (schema: any, path: string): Place | null =>
  steps(path).reduce<Place | null>((at, s) => at && below(schema, at, s), { node: schema, key: "", base: "" });

export type Kind = "text" | "date" | "number" | "numberOrWord" | "yesno" | "choice" | "choices" | "texts" | "entries" | "group" | "byKey";
const typesOf = (node: any): string[] => ([] as string[]).concat(node?.type ?? []);

export function kindOf({ node, key }: Place): Kind {
  const types = typesOf(node);
  if (node.oneOf || node.anyOf) return "numberOrWord";
  if (types.includes("array")) return node.items?.enum ? "choices" : typesOf(node.items).includes("string") ? "texts" : "entries";
  if (node.enum || FIELDS[key]?.choices || FIELDS[key]?.years) return "choice";
  if (types.includes("boolean")) return "yesno";
  if (types.includes("integer") || types.includes("number")) return types.includes("string") ? "numberOrWord" : "number";
  if (types.includes("object")) return node.properties ? "group" : "byKey";
  return node.format === "date" ? "date" : "text";
}
/** One box, against a group or a list of several. */
export const isSingle = (k: Kind): boolean => !["choices", "texts", "entries", "group", "byKey"].includes(k);

const either = (node: any): any[] => [node, ...(node.oneOf ?? node.anyOf ?? [])];
/** The words that may stand where a number is expected: Nil, Not applicable. */
export const wordsFor = (node: any): string[] =>
  either(node).flatMap((n: any) => (n.enum ?? (n.const === undefined ? [] : [n.const])) as any[]).filter((x) => typeof x === "string");
/** Any text may stand there as well as a number. */
export const takesText = (node: any): boolean => either(node).some((n) => typesOf(n).includes("string") && !n.enum);
export const isWhole = (node: any): boolean => either(node).some((n) => typesOf(n).includes("integer"));
export const leastOf = (node: any): number | undefined => either(node).map((n) => n.minimum).find((x) => x !== undefined);
export const mostOf = (node: any): number | undefined => either(node).map((n) => n.maximum).find((x) => x !== undefined);
/** What the server insists on can be changed but not taken away. */
export const isRequired = (schema: any, path: string): boolean => {
  const p = steps(path), last = p.pop();
  const above = p.length ? placeOf(schema, written(p)) : { node: schema };
  return typeof last === "string" && !!above?.node?.required?.includes(last);
};

export const choicesOf = ({ node, key }: Place): { value: string; label: string }[] =>
  ((node.enum ?? node.items?.enum ?? Object.keys(FIELDS[key]?.choices ?? {})) as any[]).filter((v) => typeof v === "string")
    .map((value) => ({ value, label: FIELDS[key]?.choices?.[value] ?? CHOICES[value] ?? guess(value) }));
export const isMoney = (key: string): boolean => !!FIELDS[key.replace(/\.\*$/, "")]?.money || /Mn$/.test(key);
export const wordsOf = (key: string): Words => {
  const map = key.endsWith(".*") ? FIELDS[key.slice(0, -2)] : undefined;          // the value of one year is called what the row is called
  return FIELDS[key] ?? (map ? { label: map.label, long: map.long } : { label: guess(key.split(".").pop()!.replace(/\[\]|\*/g, "")) });
};

/* ------------------------------------------- places that checks and tasks name */

/** Where something is answered that has a screen of its own. */
export type Elsewhere = "papers" | "years" | "files" | "text" | "pictures";

/** The places a check or a task names, as the form can open them: `[*]` means the whole list, what the data model
 *  does not know leads to what it is a part of, nothing twice, and nothing inside something that is open already. */
export function openable(schema: any, data: any, paths: string[]): { open: string[]; elsewhere: Elsewhere[] } {
  const open: string[] = [], elsewhere = new Set<Elsewhere>();
  for (const path of paths) {
    let p = steps(path);
    const any = p.indexOf("*");
    if (any >= 0) p = p.slice(0, any);
    while (p.length && !placeOf(schema, written(p))) p = p.slice(0, -1);
    // An entry that has gone, or a year that is not there yet: the list is the place to answer.
    for (let i = 1; i < p.length; i++) if (typeof p[i] === "number" && !(valueAt(data, p.slice(0, i))?.length > (p[i] as number))) p = p.slice(0, i);
    if (!p.length) continue;
    const at = written(p);
    if (p[0] === "evidence") elsewhere.add("papers");
    else if (p[0] === "narrative") elsewhere.add("text");
    else if (p[0] === "assets") elsewhere.add("pictures");
    else if (OWN_SCREEN.includes(String(p[0]))) continue;
    else if (/^financials\.(statements|annexures)/.test(at)) elsewhere.add("files");
    else if (p.length === 1) continue;                 // a whole part of the record is no answer to anything
    else if (at === "financials.periods" || (p[1] === "periods" && !valueAt(data, p.slice(0, 3)))) elsewhere.add("years");
    else open.push(at);
  }
  const once = [...new Set(open)];
  return { open: once.filter((a) => !once.some((b) => b !== a && (a.startsWith(`${b}.`) || a.startsWith(`${b}[`)))), elsewhere: [...elsewhere] };
}


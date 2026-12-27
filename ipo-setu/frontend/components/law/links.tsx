"use client";
import React from "react";
import Link from "next/link";
import { fullName } from "@/lib/clauses";
import { lawLink } from "@/lib/law";

/** A provision of the law, one click from its text. */
export function To({ source, name, children }: { source: string; name: string; children?: React.ReactNode }) {
  return <Link prefetch={false} href={lawLink(source, name)}>{children ?? fullName(name)}</Link>;
}
/** "icdr-2018#Reg 229(2)", as the server names the provisions something rests on. */
export function Provisions({ refs }: { refs: string[] }) {
  return <>{refs.map((r, i) => { const [source, ref] = r.includes("#") ? r.split("#") : ["icdr-2018", r]; return <React.Fragment key={r}>{i > 0 && ", "}<To source={source} name={ref} /></React.Fragment>; })}</>;
}

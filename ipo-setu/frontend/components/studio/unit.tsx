"use client";
// Money is typed and shown in the unit the company keeps its accounts in. The choice holds for every form.
import React, { createContext, useContext, useSyncExternalStore } from "react";
import { MONEY_UNITS, MoneyUnit } from "@/lib/numbers";

const KEY = "ipo-money-unit";
let unit: MoneyUnit | null = null;
const watchers = new Set<() => void>();
const watch = (w: () => void) => { watchers.add(w); return () => { watchers.delete(w); }; };

function current(): MoneyUnit {
  if (!unit) {
    let kept: string | null = null;
    try { kept = localStorage.getItem(KEY); } catch {}
    unit = MONEY_UNITS.find((u) => u === kept) ?? "lakh";
  }
  return unit;
}
function choose(u: MoneyUnit) {
  unit = u;
  try { localStorage.setItem(KEY, u); } catch {}
  watchers.forEach((w) => w());
}

/** The unit for the fields inside, whatever was chosen: below a sentence that says "₹96.32 million", nobody may have to
 *  notice that the box wants lakh. */
const Fixed = createContext<MoneyUnit | null>(null);
export const InUnitOf = ({ text, children }: { text: string; children: React.ReactNode }) =>
  <Fixed.Provider value={MONEY_UNITS.find((u) => text.includes(u)) ?? null}>{children}</Fixed.Provider>;

export function useMoneyUnit(): MoneyUnit {
  const chosen = useSyncExternalStore(watch, current, () => "lakh" as MoneyUnit), fixed = useContext(Fixed);
  return fixed ?? chosen;
}

export function UnitSwitch() {
  const now = useMoneyUnit();
  return (
    <span className="fe-unit">
      <span id="money-unit">Amounts in ₹</span>
      <span className="sh-seg" role="group" aria-labelledby="money-unit">
        {MONEY_UNITS.map((u) => <button key={u} type="button" aria-pressed={u === now} onClick={() => choose(u)}>{u}</button>)}
      </span>
    </span>
  );
}

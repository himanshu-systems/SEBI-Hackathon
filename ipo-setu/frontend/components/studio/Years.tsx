"use client";
/* The figures of each year side by side, as the accounts print them. The years stand in the columns, the latest first. */
import React, { useId, useState } from "react";
import { changeIssuer, useValue } from "@/lib/draft";
import { FIELDS } from "@/lib/fields";
import { below, isMoney, placeOf } from "@/lib/model";
import { withValue, yearName, yearsOf } from "@/lib/paths";
import { Button, Confirm, Field, Select } from "../ui";
import { PlainField } from "./boxes";
import { Cell } from "./form";
import { useMoneyUnit } from "./unit";

const ROWS: { title: string; keys: string[] }[] = [
  { title: "Results", keys: ["revenueFromOperationsMn", "otherIncomeMn", "totalIncomeMn", "ebitdaMn", "operatingProfitMn", "financeCostsMn", "depreciationAmortisationMn", "pbtMn", "patMn"] },
  { title: "Assets and debts", keys: ["equityShareCapitalMn", "netWorthMn", "netTangibleAssetsMn", "totalBorrowingsMn", "tradeReceivablesMn", "inventoryMn", "tradePayablesMn", "netWorkingCapitalMn"] },
  { title: "Cash flow", keys: ["cashFlowOperatingMn", "cashFlowInvestingMn", "cashFlowFinancingMn", "fcfeMn"] },
  { title: "Per share", keys: ["basicEps", "dilutedEps", "navPerShare", "ronwPct", "weightedAvgShares", "sharesOutstandingEnd"] },
];

/** The full years somebody could still add: those that have ended, India's date. */
function yearsToAdd(have: string[]): number[] {
  const [y, m] = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit" }).format(new Date()).split("-").map(Number);
  const last = m >= 4 ? y : y - 1;
  return Array.from({ length: 6 }, (_, i) => last - i).filter((x) => !have.includes(`FY${x}`));
}

export function Years({ schema }: { schema: any }) {
  const id = useId(), unit = useMoneyUnit(), periods = useValue("financials.periods");
  const list = placeOf(schema, "financials.periods")!, entry = below(schema, list, 0)!, most: number = list.node.maxItems ?? 99;
  const years = yearsOf({ financials: { periods } });
  const data = { financials: { periods } };
  const drop = (pid: string) => changeIssuer((d) => withValue(d, "financials.periods", ((r) => (r.length ? r : undefined))((d.financials?.periods ?? []).filter((p: any) => p?.periodId !== pid))));
  return (
    <div className="fe-block" role="group" aria-labelledby={id}>
      <p className="fe-title" id={id}>Figures of each year</p>
      <p className="uf-hint">As restated and signed by your auditor. A figure that was read from a file has its page below it.</p>
      {years.length > 0 && (
        <div className="scrollbox fe-table yr" tabIndex={0} role="group" aria-label="Figures of each year">
          <table className="data">
            <thead><tr><th scope="col">Amounts in ₹ {unit}</th>
              {years.map((p) => (
                <th key={p.periodId} scope="col">{yearName(p.periodId, data)}
                  <Confirm size="sm" label="Remove" variant="ghost" sure="Remove it" question={`All figures of ${yearName(p.periodId, data)} are removed from the draft.`} onConfirm={() => drop(p.periodId)} />
                </th>
              ))}
            </tr></thead>
            {ROWS.map((g) => (
              <tbody key={g.title}>
                <tr className="yr-group"><th scope="colgroup" colSpan={years.length + 1}>{g.title}</th></tr>
                {g.keys.map((k) => {
                  const place = below(schema, entry, k)!, label = FIELDS[place.key]?.label ?? k;
                  return (
                    <tr key={k}><th scope="row">{label}</th>
                      {years.map((p) => <Cell key={p.periodId} place={place} path={`financials.periods[${p.periodId}].${k}`} name={`${label}, ${yearName(p.periodId, data)}${isMoney(place.key) ? `, ₹ ${unit}` : ""}`} />)}
                    </tr>
                  );
                })}
              </tbody>
            ))}
          </table>
        </div>
      )}
      {years.length < most ? <AddYear have={years.map((p) => p.periodId)} /> : <p className="uf-hint">There is room for {most} periods. Remove one to add another.</p>}
    </div>
  );
}

function AddYear({ have }: { have: string[] }) {
  const id = useId(), choices = yearsToAdd(have);
  const [pick, setPick] = useState(""), [end, setEnd] = useState<string | undefined>();
  // The names the server gives to the periods it reads from files, so that both meet in one column.
  const part = pick === "part", stub = end ? `STUB${end.slice(0, 4)}` : "";
  const wrong = !part || !end ? "" : end.slice(5) === "03-31" ? "This is the end of a full year. Choose the year instead." : have.includes(stub) ? "This part of a year is there already." : "";
  const add = () => {
    const year = Number(pick.slice(2));
    const next = part ? { periodId: stub, kind: "stub", endDate: end } : { periodId: pick, kind: "fiscal", endDate: `${year}-03-31` };
    changeIssuer((d) => withValue(d, "financials.periods", [...(d.financials?.periods ?? []), next]));
    setPick(""); setEnd(undefined);
  };
  return (
    <div className="yr-add">
      <Field label="Add a year" htmlFor={id}>
        <Select id={id} value={pick} onChange={(e) => setPick(e.target.value)}>
          <option value="">Choose…</option>
          {choices.map((y) => <option key={y} value={`FY${y}`}>Fiscal {y} (to March 31, {y})</option>)}
          <option value="part">Part of a year, since April 1</option>
        </Select>
      </Field>
      {part && <PlainField label="Up to" kind="date" value={end} take={setEnd} hint={wrong || "The last day of these accounts."} />}
      <Button onClick={add} disabled={!pick || (part && (!end || !!wrong))}>Add</Button>
    </div>
  );
}


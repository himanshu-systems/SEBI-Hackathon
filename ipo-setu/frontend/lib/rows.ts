/** Rows of tables, as the server writes them: "Loans |  | 14.75". The same rule as `cells_of` in textnorm.py: a bar
 *  stands between two cells when nothing touches it, and an empty cell keeps its place. */

/** Where each cell of a row begins and ends. A text that is no row is one cell. */
export function cellPlaces(row: string): [number, number][] {
  const out: [number, number][] = [];
  let from = 0;
  for (let i = 0; i < row.length; i++) {
    if (row[i] !== "|" || (i > 0 && !/\s/.test(row[i - 1])) || (i + 1 < row.length && !/\s/.test(row[i + 1]))) continue;
    let end = i, next = i + 1;
    while (end > from && row[end - 1] === " ") end--;
    while (row[next] === " ") next++;
    out.push([from, end]);
    from = next;
    i = next - 1;
  }
  out.push([from, row.length]);
  return out;
}

export const cellsOf = (row: string): string[] => cellPlaces(row).map(([a, b]) => row.slice(a, b));

export const isRow = (text: string): boolean => cellPlaces(text).length > 1;

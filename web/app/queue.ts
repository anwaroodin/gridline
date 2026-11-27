// Turning queue rows into what the map shows. Pure functions, so they run in the build, in
// the browser and under `node --test` alike.
import type { QueueRow } from "./types.ts";

export type View = "local network" | "national grid";
export type Row = Pick<
  QueueRow,
  "month" | "technology" | "area" | "connection" | "gate" | "partial"
> & { low: number; high: number; naive: number };
export type Totals = { low: number; high: number; naive: number };

/** The fields the map needs, MW to 0.1, so the page carries tens of kB, not hundreds. */
export const slim = (rows: QueueRow[]): Row[] =>
  rows.map((r) => ({
    month: r.month,
    technology: r.technology,
    area: r.area,
    connection: r.connection,
    gate: r.gate,
    partial: r.partial,
    // the range: possible matches taken off too (low), certain links only (high)
    low: Math.round(r.once_possible_mw * 10) / 10,
    high: Math.round(r.once_certain_mw * 10) / 10,
    naive: Math.round(r.naive_mw * 10) / 10,
  }));

const LOCAL: Record<string, string> = {
  _P: "North Scotland",
  _N: "South Scotland",
  _H: "SSEN southern England",
  _F: "Northern Powergrid area",
  _M: "Northern Powergrid area",
  _A: "UK Power Networks area",
  _C: "UK Power Networks area",
  _J: "UK Power Networks area",
  _G: "Electricity North West area",
  _D: "SP Manweb area",
  _B: "NGED area",
  _E: "NGED area",
  _K: "NGED area",
  _L: "NGED area",
};

/** Which queue area a DNO licence area (NESO's `_A` to `_P`) is drawn as. On the national
 * grid, Scotland has two transmission owners; England and Wales has one, so it is one area. */
export function areaOf(code: string, view: View): string {
  if (view === "local network" || code === "_P" || code === "_N") return LOCAL[code];
  return "England and Wales, transmission";
}

/** Queue areas the map can draw in a view; the rest are listed beside it. */
export const drawn = (view: View) =>
  new Set(Object.keys(LOCAL).map((code) => areaOf(code, view)));

export function totals(rows: Row[]): Totals {
  const t = { low: 0, high: 0, naive: 0 };
  for (const r of rows) {
    t.low += r.low;
    t.high += r.high;
    t.naive += r.naive;
  }
  return t;
}

/** Rows grouped by `key`, each group totalled; `partial` if any row in it is. */
export function groupBy(
  rows: Row[],
  key: (r: Row) => string,
): Map<string, Totals & { partial: boolean }> {
  return new Map(
    [...Map.groupBy(rows, key)].map(([k, rs]) => [
      k,
      { ...totals(rs), partial: rs.some((r) => r.partial) },
    ]),
  );
}

export const months = (rows: Row[]) => [...new Set(rows.map((r) => r.month))].sort();

export const pick = (rows: Row[], month: string, view: View) =>
  rows.filter((r) => r.month === month && r.connection === view);

/** Gates in the order the bar draws them. */
export const GATES = ["2", "1", "blank", "regional"] as const;
export const GATE_LABEL: Record<string, string> = {
  "2": "Gate 2",
  "1": "Gate 1",
  blank: "No gate yet",
  regional: "Regional list (no gates)",
};

// Searching the project index in the browser. Pure functions, so `node --test` runs them.
// /data/search.json is written by `gridline site`: column names once, then one array per
// project, in that order.

export type Hit = {
  project_id: string;
  name: string | null;
  developer: string | null;
  technology: string;
  mw_total: number | null;
  status: string | null;
  gate: string | null;
  effective_from: string | null; // ISO date: the date it is due to connect
  area: string;
  registers: string; // ";"-separated
  live: boolean; // still on some list
  overdue: boolean; // still waiting, and its date has passed
};

export type Index = { columns: (keyof Hit)[]; rows: unknown[][] };

export const decode = ({ columns, rows }: Index): Hit[] =>
  rows.map((r) => Object.fromEntries(columns.map((c, i) => [c, r[i]])) as Hit);

/** The filters a view can set, as they appear in the address (/projects?tech=solar). */
export const FILTERS = [
  "q", // words in the name, developer or Gridline ID
  "tech",
  "area",
  "status",
  "list", // a register code, or "two" for projects on two lists
  "min", // MW
  "max",
  "from", // year due to connect
  "to",
  "overdue", // "1": its date has passed
  "gone", // "1": include projects no longer on any list
  "sort", // "mw" (default), "name" or "date"
] as const;

export type Filters = Partial<Record<(typeof FILTERS)[number], string>>;

export const fromParams = (p: URLSearchParams): Filters =>
  Object.fromEntries(FILTERS.flatMap((k) => (p.get(k) ? [[k, p.get(k)!]] : [])));

const words = (s: string) => s.toLowerCase().split(/\s+/).filter(Boolean);

export function search(hits: Hit[], f: Filters): Hit[] {
  const q = words(f.q ?? "");
  const num = (s?: string) => (s && Number.isFinite(Number(s)) ? Number(s) : null);
  const [min, max, from, to] = [f.min, f.max, f.from, f.to].map(num);
  const out = hits.filter((h) => {
    if (!f.gone && !h.live) return false;
    if (f.tech && h.technology !== f.tech) return false;
    if (f.area && h.area !== f.area) return false;
    if (f.status && h.status !== f.status) return false;
    if (f.overdue && !h.overdue) return false;
    const lists = h.registers.split(";");
    if (f.list && (f.list === "two" ? lists.length < 2 : !lists.includes(f.list))) return false;
    if (min !== null && (h.mw_total ?? 0) < min) return false;
    if (max !== null && (h.mw_total ?? 0) > max) return false;
    if (from !== null || to !== null) {
      const year = h.effective_from ? Number(h.effective_from.slice(0, 4)) : null;
      if (year === null) return false;
      if (from !== null && year < from) return false;
      if (to !== null && year > to) return false;
    }
    if (q.length) {
      const text = `${h.name ?? ""} ${h.developer ?? ""} ${h.project_id}`.toLowerCase();
      if (!q.every((w) => text.includes(w))) return false;
    }
    return true;
  });
  const by: Record<string, (a: Hit, b: Hit) => number> = {
    name: (a, b) => (a.name ?? "").localeCompare(b.name ?? ""),
    // undated last
    date: (a, b) => (a.effective_from ?? "9").localeCompare(b.effective_from ?? "9"),
    mw: (a, b) => (b.mw_total ?? 0) - (a.mw_total ?? 0),
  };
  return out.sort(by[f.sort ?? "mw"] ?? by.mw);
}

/** Every value a column takes, sorted: the options of a filter's list. */
export const values = (hits: Hit[], key: "technology" | "area" | "status") =>
  [...new Set(hits.map((h) => h[key]).filter((v): v is string => !!v))].sort();

const CSV_COLUMNS: (keyof Hit)[] = [
  "project_id",
  "name",
  "developer",
  "technology",
  "mw_total",
  "status",
  "gate",
  "effective_from",
  "area",
  "registers",
  "live",
  "overdue",
];

/** The view as CSV; a value with a comma, quote or line break is quoted. */
export function csv(hits: Hit[]): string {
  const cell = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
  };
  return [CSV_COLUMNS, ...hits.map((h) => CSV_COLUMNS.map((c) => h[c]))]
    .map((r) => r.map(cell).join(","))
    .join("\r\n");
}

/** Short names for the register codes. */
export const LISTS: Record<string, string> = {
  tec: "NESO TEC",
  embedded: "NESO Embedded",
  ssen: "SSEN",
  npg: "Northern Powergrid",
  ukpn: "UK Power Networks",
  spen: "SP Energy Networks",
  enwl: "SP Electricity North West",
};

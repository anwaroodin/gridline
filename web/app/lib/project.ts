// One project's detail, as `gridline site` writes it to /data/projects/<c>.json (c: the
// ID's first character after "GL-"), turned into what the project page shows. Pure
// functions, so `node --test` runs them.
import type { Hit } from "./search.ts";

export type Link = {
  register: string;
  key: string;
  source_id: string | null;
  method: string; // id, rule, jev or override
  confidence: number | null;
  evidence: string | null;
};
export type Version = {
  register: string;
  key: string;
  project_name: string | null;
  customer_name: string | null;
  connection_site: string | null;
  stage: string | null;
  mw_total: number | null;
  effective_from: string | null;
  status: string | null;
  gate: string | null;
  low_confidence: boolean;
  valid_from: string;
  valid_to: string | null; // null: still in the newest release
};
export type Event = {
  register: string;
  published: string;
  key: string;
  event_type: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  days: number | null;
  low_confidence: boolean;
};
export type Project = Hit & {
  plant_type: string | null;
  first_seen: string;
  rows: Link[];
  versions: Version[];
  events: Event[];
  possible: { other: string; other_name: string | null; probability: number | null }[];
  repd: Repd[]; // its record in the government's planning database, if found
};
export type Repd = {
  ref_id: string;
  name: string | null;
  status: string | null;
  under_construction: string | null;
  operational: string | null; // the date it began operating
  x: number | null; // British National Grid metres
  y: number | null;
  similarity: number;
  evidence: string;
};

/** The file a project's detail is in. */
export const shard = (id: string) => `/data/projects/${id.charAt(3)}.json`;

/** One lane per register row: its periods on the list, as fractions of [start, end]. */
export function lanes(p: Project, end: string) {
  const start = p.versions.reduce((d, v) => (v.valid_from < d ? v.valid_from : d), end);
  const t = (iso: string) => Date.parse(iso);
  const span = Math.max(t(end) - t(start), 1);
  const at = (iso: string) => (t(iso) - t(start)) / span;
  return {
    start,
    end,
    lanes: p.rows.map((row) => ({
      row,
      bars: p.versions
        .filter((v) => v.register === row.register && v.key === row.key)
        .map((v) => ({ v, from: at(v.valid_from), to: at(v.valid_to ?? end) })),
    })),
  };
}

export type Entry = { date: string; register: string; text: string; probably: boolean };

const mw = (s: string | null) => (s === null ? "unknown" : `${Number(s).toLocaleString("en-GB")} MW`);
const month = (iso: string | null) =>
  iso
    ? new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", {
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      })
    : "none";

/** An event in plain words. */
export function describe(e: Event): string {
  switch (e.event_type) {
    case "added":
      return "Added to the list";
    case "withdrawn":
      return "Left the list";
    case "removed_from_register":
      // UKPN moved Gate 1 projects off its list in the reform: not always a cancellation
      return "Dropped from the list (withdrawn, or moved by the connection reform)";
    case "capacity_changed":
      return `Size changed from ${mw(e.old_value)} to ${mw(e.new_value)}`;
    case "date_slipped": {
      const m = Math.round((e.days ?? 0) / 30.44);
      const by = m === 0 ? "" : m > 0 ? `, ${m} months later` : `, ${-m} months earlier`;
      return `Date to connect moved from ${month(e.old_value)} to ${month(e.new_value)}${by}`;
    }
    case "status_changed":
      return `Status changed from ${e.old_value ?? "none"} to ${e.new_value ?? "none"}`;
    case "gate_assigned":
      return `Put in Gate ${e.new_value}`;
    case "connected":
      return `Connected: ${mw(e.new_value)} now on the network`;
    case "renamed":
      return `Renamed from "${e.old_value}" to "${e.new_value}"`;
    case "stage_split":
      return "Split into stages on the list";
    default:
      return e.event_type.replaceAll("_", " ");
  }
}

/** The change log, newest first. A row that leaves a list and comes back under the same key
 * is one entry: in the older regional files (no row IDs) that is often a matching gap. */
export function changeLog(events: Event[]): Entry[] {
  const out: Entry[] = [];
  const left = new Map<string, number>(); // register|key -> index in out of its last leaving
  const sorted = [...events].sort((a, b) => a.published.localeCompare(b.published));
  for (const e of sorted) {
    const k = `${e.register}|${e.key}`;
    const i = left.get(k);
    if (e.event_type === "added" && i !== undefined) {
      const gone = out[i];
      out[i] = {
        ...gone,
        text: `Off the list from ${month(gone.date)} until ${month(e.published)}${
          gone.probably || e.low_confidence ? ", possibly a matching gap" : ""
        }`,
        probably: gone.probably || e.low_confidence,
      };
      left.delete(k);
      continue;
    }
    if (e.event_type === "withdrawn" || e.event_type === "removed_from_register") {
      left.set(k, out.length);
    }
    out.push({ date: e.published, register: e.register, text: describe(e), probably: e.low_confidence });
  }
  return out.reverse();
}

/** How a register row joined the project, in plain words. */
export function how(l: Link): string {
  if (l.method === "id") return l.source_id ? "Certain: its official ID" : "Certain";
  if (l.method === "override") return "Linked by hand";
  const sure = l.confidence === null ? "" : `, ${Math.round(l.confidence * 100)}% likely`;
  return `Matched by name, place and size${sure}`;
}

// The match notes in plain words: a saved model answer reads as an automatic check
export const evidence = (s: string) =>
  s.replace(/Jev P\(same\) (\d(?:\.\d+)?)/g, (_, p) => `automatic check ${Math.round(+p * 100)}%`);

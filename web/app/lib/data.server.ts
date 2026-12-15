// Build-time only: reads the JSON `gridline site` writes. The `.server` name keeps this
// file, and the data it reads, out of the browser bundle.
import { readFile } from "node:fs/promises";

import type { QueueRow, Release } from "./types.ts";

const files = new Map<string, Promise<unknown>>();

function load<T>(name: string): Promise<T> {
  // the build runs from web/, next to web/data/
  const path = `data/${name}.json`;
  if (!files.has(name)) {
    files.set(
      name,
      readFile(path, "utf-8").then(JSON.parse, () => {
        throw new Error(
          `${path} is missing: run \`uv run gridline diff\` then \`uv run gridline site\``,
        );
      }),
    );
  }
  return files.get(name) as Promise<T>;
}

export const queue = () => load<QueueRow[]>("queue");
export const releases = () => load<Release[]>("releases");

/** The newest month's rows. */
export async function latest(): Promise<QueueRow[]> {
  const rows = await queue();
  const month = rows.reduce((m, r) => (r.month > m ? r.month : m), "");
  return rows.filter((r) => r.month === month);
}

/** Each register's newest release date and how many releases are held. */
export async function registers(): Promise<
  { register: string; newest: string; count: number }[]
> {
  const by = Map.groupBy(await releases(), (r) => r.register);
  return [...by].map(([register, rs]) => ({
    register,
    newest: rs.reduce((d, r) => (r.published > d ? r.published : d), ""),
    count: rs.length,
  }));
}

/** How many projects Gridline tracks: the search index, which the browser also fetches. */
export const projectCount = async () =>
  JSON.parse(await readFile("public/data/search.json", "utf-8")).rows.length as number;

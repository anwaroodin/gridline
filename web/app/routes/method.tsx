import { registers } from "~/lib/data.server";
import { day } from "~/lib/format";
import { BOUNDARIES, MISSING, SOURCES } from "~/lib/sources";

import type { Route } from "./+types/method";

export const meta = () => [{ title: "Data and method · Gridline" }];

export async function loader() {
  const order = Object.keys(SOURCES);
  const rs = await registers();
  // a register missing from SOURCES (newly added) sorts last
  const rank = (r: string) => (order.indexOf(r) + 1 || order.length + 1);
  rs.sort((a, b) => rank(a.register) - rank(b.register));
  return { registers: rs };
}

export default function Method({ loaderData }: Route.ComponentProps) {
  return (
    <div className="page">
      <h1>Data and method</h1>
      <p>
        Gridline reads GB's public grid connection registers, keeps every release, and links
        each project across them under one ID. Every figure here is built from those files.
      </p>

      <h2>Registers held</h2>
      <div className="tbl">
        <table>
          <thead>
            <tr>
              <th scope="col">Register</th>
              <th scope="col" className="num">
                Newest release
              </th>
              <th scope="col" className="num">
                Releases held
              </th>
              <th scope="col">Licence</th>
            </tr>
          </thead>
          <tbody>
            {loaderData.registers.map((r) => {
              // a register added since SOURCES was written shows by its code, not a crash
              const s = SOURCES[r.register];
              return (
                <tr key={r.register}>
                  <th scope="row">{s ? <a href={s.url}>{s.name}</a> : r.register}</th>
                  <td className="num">{day(r.newest)}</td>
                  <td className="num">{r.count}</td>
                  <td>{s ? <a href={s.licenceUrl}>{s.licence}</a> : "See the README"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p>
        Not held yet: {MISSING.map((m) => `${m.name}, covering ${m.area}`).join("; ")}. Totals for
        those areas are partial.
      </p>

      <h2>How the queue is counted once</h2>
      <ol>
        <li>
          <strong>Added up.</strong> Every row's MW that has an agreement but isn't connected
          yet.
        </li>
        <li>
          <strong>Stages.</strong> The TEC Register repeats a staged project's earlier
          stages (Hornsea 3: 2,250 MW, then 3,000 MW in total), so each project counts once,
          at its last stage.
        </li>
        <li>
          <strong>Two lists.</strong> A project on a regional register that is linked to a
          national project keeps only the national figure. The range runs from certain links
          only to possible matches too.
        </li>
      </ol>
      <p>
        The <strong>Local networks / National grid</strong> switch splits the queue in two: the national grid (a TEC
        project connected straight to transmission) and local networks (everything on a
        regional network, including TEC's embedded projects). Areas are compared on the same
        level.
      </p>

      <h2>Project pages</h2>
      <p>
        Each project page lists every row of the project on every list, how each row was
        linked, and what changed from one release to the next.
      </p>
      <ul>
        <li>
          <strong>Probably.</strong> Older regional files (SSEN before October 2026, Northern
          Powergrid before May 2026) have no row IDs, so Gridline matched rows between
          releases by name, place and size. Changes seen that way are marked "probably". A
          row that drops off and returns is shown once, as a possible matching gap.
        </li>
        <li>
          <strong>Date to connect has passed.</strong> The project still has capacity waiting,
          and a date on its list is earlier than that list's newest release. Lists are often
          slow to update these dates, so it means the published date is out of date, not that
          the project has failed.
        </li>
        <li>
          <strong>History starts</strong> on 19 November 2026 for the national TEC list,
          August 2023 for SSEN and January 2022 for Northern Powergrid. NESO doesn't publish
          older TEC releases.
        </li>
      </ul>

      <h2>Credits</h2>
      <ul>
        {[...new Set(Object.values(SOURCES).map((s) => s.credit))].map((c) => (
          <li key={c}>{c}.</li>
        ))}
        <li>
          {BOUNDARIES.credit} (<a href={BOUNDARIES.url}>{BOUNDARIES.name}</a>), simplified for
          the web.
        </li>
      </ul>
    </div>
  );
}

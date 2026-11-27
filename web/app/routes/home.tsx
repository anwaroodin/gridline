import { NavLink } from "react-router";

import { latest } from "~/data.server";
import { gw, gwRange, monthName, sum } from "~/format";
import { MISSING } from "~/sources";

import type { Route } from "./+types/home";

export const meta = () => [
  { title: "Gridline · the real size of GB's grid connection queue" },
  {
    name: "description",
    content:
      "GB's grid connection queue with each project counted once, from the national and regional registers.",
  },
];

export async function loader() {
  const rows = await latest();
  const total = (rs: typeof rows) => ({
    naive: sum(rs, (r) => r.naive_mw),
    low: sum(rs, (r) => r.real_high_mw), // fewest MW: possible duplicates taken off too
    high: sum(rs, (r) => r.real_low_mw),
  });
  return {
    month: rows[0].month,
    all: total(rows),
    byConnection: (["national grid", "local network"] as const).map((c) => ({
      connection: c,
      ...total(rows.filter((r) => r.connection === c)),
    })),
    partial: rows.some((r) => r.partial),
  };
}

export default function Home({ loaderData: d }: Route.ComponentProps) {
  return (
    <>
      <h1>The real size of GB's grid connection queue</h1>
      <p className="headline">
        <span className="num">
          {gwRange(d.all.low, d.all.high)} GW
        </span>
        <span>
          waiting to connect in {monthName(d.month)}, each project counted once
        </span>
      </p>
      <p>
        Adding up every register's rows gives <span className="num">{gw(d.all.naive)} GW</span>.
        That counts staged projects at every stage, and projects listed by both the national
        and a regional register twice.
      </p>
      <div className="tbl">
        <table>
          <caption>Waiting to connect, {monthName(d.month)}, GW</caption>
          <thead>
            <tr>
              <th scope="col">Connects to</th>
              <th scope="col" className="num">
                Added up
              </th>
              <th scope="col" className="num">
                Counted once
              </th>
            </tr>
          </thead>
          <tbody>
            {d.byConnection.map((c) => (
              <tr key={c.connection}>
                <th scope="row">{c.connection}</th>
                <td className="num">{gw(c.naive)}</td>
                <td className="num">{gwRange(c.low, c.high)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {d.partial && (
        <p className="note">
          <strong>Partial.</strong> Not held yet: {MISSING.join(", ")}. Projects only on{" "}
          {MISSING.length > 1 ? "those lists" : "that list"} are missing.{" "}
          <NavLink to="/method">What's covered</NavLink>
        </p>
      )}
    </>
  );
}

import { useState } from "react";
import { NavLink } from "react-router";

import { latest, queue } from "~/data.server";
import { gw, gwRange, monthName } from "~/format";
import { QueueMap } from "~/map";
import {
  drawn,
  GATE_LABEL,
  GATES,
  groupBy,
  months,
  pick,
  slim,
  totals,
  type View,
} from "~/queue";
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
  const now = slim(await latest());
  return { month: now[0].month, all: totals(now), rows: slim(await queue()) };
}

const VIEWS: { view: View; hint: string }[] = [
  { view: "local network", hint: "on regional networks, area by area" },
  { view: "national grid", hint: "connected straight to transmission" },
];

export default function Home({ loaderData: d }: Route.ComponentProps) {
  const [view, setView] = useState<View>("local network");
  const [month, setMonth] = useState(d.month);
  const [selected, setSelected] = useState<string | null>(null);

  const ms = months(d.rows.filter((r) => r.connection === view));
  const shown = ms.includes(month) ? month : ms[ms.length - 1];
  const rows = pick(d.rows, shown, view);
  const all = totals(rows);
  const byArea = groupBy(rows, (r) => r.area);
  const byGate = groupBy(rows, (r) => r.gate);
  const gates = GATES.filter((g) => byGate.has(g));
  const onMap = drawn(view);
  // the darkest shade is the view's biggest area in any month, so the slider shows change
  const max = Math.max(
    ...ms.flatMap((m) =>
      [...groupBy(pick(d.rows, m, view), (r) => r.area).values()].map((t) => t.high),
    ),
  );
  const tech = selected
    ? [...groupBy(rows.filter((r) => r.area === selected), (r) => r.technology)].sort(
        (a, b) => b[1].high - a[1].high,
      )
    : [];

  return (
    <>
      <h1>The real size of GB's grid connection queue</h1>
      <p className="headline">
        <span className="num">{gwRange(d.all.low, d.all.high)} GW</span>
        <span>waiting to connect in {monthName(d.month)}, each project counted once</span>
      </p>
      <p>
        Adding up every register's rows gives <span className="num">{gw(d.all.naive)} GW</span>.
        That counts staged projects at every stage, and projects listed by both the national
        and a regional register twice.
      </p>
      <p className="note">
        <strong>Partial.</strong> Not held yet: {MISSING.join(", ")}. Projects only on{" "}
        {MISSING.length > 1 ? "those lists" : "that list"} are missing, and{" "}
        {MISSING.length > 1 ? "their areas are" : "its area is"} hatched.{" "}
        <NavLink to="/method">What's covered</NavLink>
      </p>

      <h2>Where it waits</h2>
      <div className="controls">
        <fieldset>
          <legend>Connects to</legend>
          {VIEWS.map((v) => (
            <label key={v.view}>
              <input
                type="radio"
                name="view"
                checked={view === v.view}
                onChange={() => {
                  setView(v.view);
                  setSelected(null);
                }}
              />{" "}
              {v.view} <span className="hint">({v.hint})</span>
            </label>
          ))}
        </fieldset>
        <label className="month">
          <span>
            Month: <strong>{monthName(shown)}</strong>
          </span>
          <input
            type="range"
            min={0}
            max={ms.length - 1}
            value={ms.indexOf(shown)}
            onChange={(e) => setMonth(ms[Number(e.target.value)])}
            aria-valuetext={monthName(shown)}
            disabled={ms.length < 2}
          />
        </label>
        {ms.length < 2 && (
          <p className="hint">
            The national register's history starts in November 2026: NESO keeps no older
            releases.
          </p>
        )}
      </div>

      <div className="mapgrid">
        <QueueMap
          view={view}
          byArea={byArea}
          max={max}
          selected={selected}
          onSelect={(a) => setSelected(a === selected ? null : a)}
        />
        <div>
          <p className="total">
            <span className="num">{gwRange(all.low, all.high)} GW</span> {view},{" "}
            {monthName(shown)}
          </p>
          <div className="tbl">
            <table>
              <caption>By area, GW counted once. Select one for its technologies.</caption>
              <tbody>
                {[...byArea]
                  .sort((a, b) => b[1].high - a[1].high)
                  .map(([name, t]) => (
                    <tr key={name} className={name === selected ? "picked" : undefined}>
                      <th scope="row">
                        <button
                          type="button"
                          className="link"
                          aria-pressed={name === selected}
                          onClick={() => setSelected(name === selected ? null : name)}
                        >
                          {name}
                        </button>
                        {t.partial && <span className="tag">partial</span>}
                        {!onMap.has(name) && <span className="tag">not on the map</span>}
                      </th>
                      <td className="num">{gwRange(t.low, t.high)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <div aria-live="polite">
            {selected && (
              <div className="tbl">
                <table>
                  <caption>{selected}, by technology, GW counted once</caption>
                  <tbody>
                    {tech.map(([name, t]) => (
                      <tr key={name}>
                        <th scope="row">{name}</th>
                        <td className="num">{gwRange(t.low, t.high)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      <h2>By gate</h2>
      <p>
        Connections reform sorts national projects into Gate 2 (ready to go ahead) and Gate 1
        (not yet). Regional lists don't record a gate.
      </p>
      <div className="gatebar" aria-hidden="true">
        {gates.map((g) => (
          <div key={g} className={`g-${g}`} style={{ flexGrow: byGate.get(g)!.high }} />
        ))}
      </div>
      <div className="tbl">
        <table>
          <caption>
            {view}, {monthName(shown)}, GW counted once
          </caption>
          <tbody>
            {gates.map((g) => (
              <tr key={g}>
                <th scope="row">
                  <span className={`key g-${g}`} aria-hidden="true" /> {GATE_LABEL[g]}
                </th>
                <td className="num">{gwRange(byGate.get(g)!.low, byGate.get(g)!.high)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

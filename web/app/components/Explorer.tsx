// "Where projects are waiting": the network switch, month slider, map and area bars. The
// gate section below it follows the same month and network.
import { useState } from "react";
import { Link } from "react-router";

import { Gates } from "~/components/Gates";
import { TechIcon } from "~/components/icons";
import { QueueMap } from "~/components/QueueMap";
import { gwRange, monthName } from "~/lib/format";
import { drawn, groupBy, months, pick, totals, type Row, type View } from "~/lib/queue";

const VIEWS: { view: View; label: string }[] = [
  { view: "local network", label: "Local networks" },
  { view: "national grid", label: "National grid" },
];

export function Explorer({ rows: all, latest }: { rows: Row[]; latest: string }) {
  const [view, setView] = useState<View>("local network");
  const [month, setMonth] = useState(latest);
  const [selected, setSelected] = useState<string | null>(null);

  const ms = months(all.filter((r) => r.connection === view));
  const shown = ms.includes(month) ? month : ms[ms.length - 1];
  const rows = pick(all, shown, view);
  const total = totals(rows);
  const byArea = [...groupBy(rows, (r) => r.area)].sort((a, b) => b[1].high - a[1].high);
  const onMap = drawn(view);
  // the darkest shade is the view's biggest area in any month, so the slider shows change
  const max = Math.max(
    ...ms.flatMap((m) =>
      [...groupBy(pick(all, m, view), (r) => r.area).values()].map((t) => t.high),
    ),
  );
  const widest = byArea[0]?.[1].high ?? 1;
  const tech = selected
    ? [...groupBy(rows.filter((r) => r.area === selected), (r) => r.technology)]
        .filter(([, t]) => t.high > 0)
        .sort((a, b) => b[1].high - a[1].high)
    : [];

  return (
    <>
      <section className="section" aria-labelledby="where">
        <header className="section-head">
          <h2 id="where">Where projects are waiting</h2>
          <p>
            Local networks carry smaller projects area by area; the national grid carries
            large ones connected straight to transmission. Darker areas have more waiting.
            Hatched areas are missing a list, so their figures are too low.
          </p>
        </header>

        <div className="explorer">
          <div className="toolbar">
            <div className="segmented" role="radiogroup" aria-label="Network">
              {VIEWS.map((v) => (
                <button
                  key={v.view}
                  type="button"
                  role="radio"
                  aria-checked={view === v.view}
                  onClick={() => {
                    setView(v.view);
                    setSelected(null);
                  }}
                >
                  {v.label}
                </button>
              ))}
            </div>
            <label className="month">
              <span className="month-label">
                <span>Month</span>
                <strong>{monthName(shown)}</strong>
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
              {ms.length < 2 && (
                <span className="hint">National grid history starts in {monthName(ms[0])}.</span>
              )}
            </label>
          </div>

          <div className="explorer-body">
            <div className="map-wrap">
              <QueueMap
                view={view}
                byArea={new Map(byArea)}
                max={max}
                selected={selected}
                onSelect={(a) => setSelected(a === selected ? null : a)}
              />
              <div className="legend" aria-hidden="true">
                <span>Less</span>
                <span className="ramp" />
                <span>More waiting</span>
                <span className="hatch-key" />
                <span>List incomplete</span>
              </div>
            </div>

            <div className="picker">
              <p className="picker-total">
                <span className="picker-num">{gwRange(total.low, total.high)} GW</span>
                <span>waiting in {monthName(shown)}</span>
              </p>
              <ul className="bars">
                {byArea.map(([name, t]) => (
                  <li key={name}>
                    <button
                      type="button"
                      aria-pressed={name === selected}
                      onClick={() => setSelected(name === selected ? null : name)}
                    >
                      <span className="bar-name">
                        {name}
                        {t.partial && <small>incomplete</small>}
                        {!onMap.has(name) && <small>not on map</small>}
                      </span>
                      <span className="bar-value">{gwRange(t.low, t.high)} GW</span>
                      <span className="bar" aria-hidden="true">
                        <span
                          className={t.partial ? "partial" : undefined}
                          style={{ width: `${Math.max((t.high / widest) * 100, 1)}%` }}
                        />
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <div aria-live="polite">
                {selected ? (
                  <div className="detail">
                    <h3>{selected}: by technology</h3>
                    <ul className="bars compact">
                      {tech.map(([name, t]) => (
                        <li key={name}>
                          <span className="bar-name">
                            <TechIcon tech={name} />
                            {name[0].toUpperCase() + name.slice(1)}
                          </span>
                          <span className="bar-value">{gwRange(t.low, t.high)} GW</span>
                          <span className="bar" aria-hidden="true">
                            <span
                              style={{
                                width: `${Math.max((t.high / tech[0][1].high) * 100, 1)}%`,
                              }}
                            />
                          </span>
                        </li>
                      ))}
                    </ul>
                    <p>
                      <Link to={`/projects?area=${encodeURIComponent(selected)}`}>
                        List the projects in {selected}
                      </Link>
                    </p>
                  </div>
                ) : (
                  <p className="hint">
                    Select an area to break it down by technology and list its projects.
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <Gates rows={rows} view={view} month={shown} />
    </>
  );
}

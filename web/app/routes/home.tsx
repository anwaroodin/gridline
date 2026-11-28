import { useState } from "react";
import { Link } from "react-router";

import { latest, projectCount, queue, registers } from "~/data.server";
import { day, gw, gwRange, monthName, sum } from "~/format";
import { MISSING } from "~/sources";
import { Scene, TechIcon } from "~/icons";
import { QueueMap } from "~/map";
import { drawn, GATES, groupBy, months, pick, slim, totals, type View } from "~/queue";

import type { Route } from "./+types/home";

export const meta = () => [
  { title: "Gridline: Britain's grid connection queue, counted once" },
  {
    name: "description",
    content:
      "Thousands of energy projects are waiting to connect to Britain's grid. Their official lists overlap. Gridline links them and counts each project once.",
  },
];

export async function loader() {
  const now = await latest();
  const regs = await registers();
  return {
    month: now[0].month,
    added: sum(now, (r) => r.naive_mw),
    staged: sum(now, (r) => r.staged_mw),
    once: totals(slim(now)),
    updated: regs.reduce((d, r) => (r.newest > d ? r.newest : d), ""),
    registers: regs.length,
    regional: regs.filter((r) => !["tec", "embedded"].includes(r.register)).length,
    projects: await projectCount(),
    rows: slim(await queue()),
  };
}

type Data = Route.ComponentProps["loaderData"];

export default function Home({ loaderData: d }: Route.ComponentProps) {
  return (
    <>
      <Hero d={d} />
      <Explore rows={d.rows} latest={d.month} />
      <HowItWorks />
    </>
  );
}

function Hero({ d }: { d: Data }) {
  const steps = [
    {
      label: "Added up from the published lists",
      low: d.added,
      high: d.added,
      note: `Every project waiting on the two national lists and the ${d.regional} regional lists held so far.`,
    },
    {
      label: "Staged wind farms counted once",
      low: d.staged,
      high: d.staged,
      note: "Hornsea 3 is listed at 2,250 MW and again at 3,000 MW. It is one 3,000 MW wind farm.",
    },
    {
      label: "Projects on two lists counted once",
      low: d.once.low,
      high: d.once.high,
      note: "Projects on both the national list and a regional one are kept once. Some links are certain, others likely, hence the range.",
    },
  ];
  return (
    <section className="hero" aria-labelledby="title">
      <div className="hero-intro">
        <h1 id="title">Britain's grid connection queue, counted once</h1>
        <p className="lede">
          Wind farms, solar parks and batteries can't supply power until the grid connects
          them, and thousands are waiting. The official lists overlap, so adding them up
          overstates the queue. Gridline links the lists and counts each project once.
        </p>
        <Scene />
        <dl className="facts">
          <div>
            <dt>Projects tracked</dt>
            <dd>{d.projects.toLocaleString("en-GB")}</dd>
          </div>
          <div>
            <dt>Registers combined</dt>
            <dd>{d.registers}</dd>
          </div>
          <div>
            <dt>Latest release</dt>
            <dd>{day(d.updated)}</dd>
          </div>
        </dl>
      </div>

      <figure className="steps-chart">
        <figcaption>
          <strong>Capacity waiting to connect, {monthName(d.month)}</strong>
          <span>Gigawatts (GW)</span>
        </figcaption>
        <ol>
          {steps.map((s, i) => {
            const cut = i > 0 ? steps[i - 1].high - s.high : 0;
            return (
              <li key={s.label} className={i === steps.length - 1 ? "final" : undefined}>
                <div className="step-head">
                  <span className="step-label">{s.label}</span>
                  <span className="step-value">{gwRange(s.low, s.high)} GW</span>
                </div>
                <div className="track" aria-hidden="true">
                  <span className="fill" style={{ width: `${(s.low / d.added) * 100}%` }} />
                  {s.high > s.low && (
                    <span
                      className="fill range"
                      style={{ width: `${((s.high - s.low) / d.added) * 100}%` }}
                    />
                  )}
                </div>
                <p className="step-note">
                  {cut > 0 && <span className="cut">−{gw(cut)} GW. </span>}
                  {s.note}
                </p>
              </li>
            );
          })}
        </ol>
        {MISSING.length > 0 && (
          <p className="chart-note">
            Partial: the regional list from {MISSING.map((m) => m.name).join(" and ")} isn't held
            yet, so smaller projects in {MISSING.map((m) => m.area).join(" and ")} are missing.{" "}
            <Link to="/method">What's covered</Link>
          </p>
        )}
      </figure>
    </section>
  );
}

const VIEWS: { view: View; label: string }[] = [
  { view: "local network", label: "Local networks" },
  { view: "national grid", label: "National grid" },
];

const GATE_TEXT: Record<string, { name: string; text: string }> = {
  "2": { name: "Gate 2", text: "Shown they are ready; they keep their place." },
  "1": { name: "Gate 1", text: "Not ready yet, so no firm connection date." },
  blank: { name: "Not yet sorted", text: "On the national list without a gate." },
  regional: { name: "Regional lists", text: "These lists don't record a gate." },
};

function Explore({ rows: all, latest }: { rows: Data["rows"]; latest: string }) {
  const [view, setView] = useState<View>("local network");
  const [month, setMonth] = useState(latest);
  const [selected, setSelected] = useState<string | null>(null);

  const ms = months(all.filter((r) => r.connection === view));
  const shown = ms.includes(month) ? month : ms[ms.length - 1];
  const rows = pick(all, shown, view);
  const total = totals(rows);
  const byArea = [...groupBy(rows, (r) => r.area)].sort((a, b) => b[1].high - a[1].high);
  const byGate = groupBy(rows, (r) => r.gate);
  const gates = GATES.filter((g) => byGate.has(g));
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
                  </div>
                ) : (
                  <p className="hint">Select an area to break it down by technology.</p>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="section" aria-labelledby="gates">
        <header className="section-head">
          <h2 id="gates">Ready to build, or not yet</h2>
          <p>
            Under the reformed connection rules, the national list sorts projects into two
            groups. Gate 2 projects have shown they are ready, for example by securing land,
            and keep their place in the queue. Gate 1 projects haven't yet.
          </p>
        </header>
        <div className="gates-body">
          <p className="chart-title">
            {view === "local network" ? "Local networks" : "National grid"},{" "}
            {monthName(shown)}
          </p>
          <div className="gatebar" aria-hidden="true">
            {gates.map((g) => (
              <span key={g} className={`g-${g}`} style={{ flexGrow: byGate.get(g)!.high }} />
            ))}
          </div>
          <dl className="gate-key">
            {gates.map((g) => (
              <div key={g}>
                <dt>
                  <span className={`swatch g-${g}`} aria-hidden="true" />
                  {GATE_TEXT[g].name}
                </dt>
                <dd className="gate-value">
                  {gwRange(byGate.get(g)!.low, byGate.get(g)!.high)} GW
                </dd>
                <dd className="gate-text">{GATE_TEXT[g].text}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </>
  );
}

function HowItWorks() {
  const steps = [
    {
      title: "Archive every release",
      text: "The official lists overwrite themselves. Gridline keeps each release, twice weekly for the national list and monthly for the regional ones, so every change can be traced.",
    },
    {
      title: "Link projects across lists",
      text: "Matching rules give each project one ID across the national and regional lists. In a hand-checked sample, 98.6% of links are correct.",
    },
    {
      title: "Publish openly",
      text: "The dataset is rebuilt every day and free to download. This site is generated from the same files.",
      link: { to: "https://github.com/anwaroodin/gridline/releases/tag/data", text: "Download the data" },
    },
  ];
  return (
    <section className="section" aria-labelledby="how">
      <header className="section-head">
        <h2 id="how">How it works</h2>
      </header>
      <ol className="how">
        {steps.map((s, i) => (
          <li key={s.title}>
            <span className="how-num" aria-hidden="true">
              {i + 1}
            </span>
            <h3>{s.title}</h3>
            <p>
              {s.text} {s.link && <a href={s.link.to}>{s.link.text}</a>}
            </p>
          </li>
        ))}
      </ol>
      <p className="stack">
        Built with Python and Polars for the data pipeline, and TypeScript with React Router
        for this site, served as static files from Cloudflare.{" "}
        <a href="https://github.com/anwaroodin/gridline">View the source on GitHub</a>.
      </p>
    </section>
  );
}

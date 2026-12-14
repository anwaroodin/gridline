// The opening: what the queue is, three facts, and the step chart from the lists as
// published to each project counted once.
import { Form, Link } from "react-router";

import { Scene } from "~/components/icons";
import { day, gw, gwRange, monthName } from "~/lib/format";
import type { Totals } from "~/lib/queue";
import { MISSING } from "~/lib/sources";

export type HeroData = {
  month: string;
  added: number;
  staged: number;
  once: Totals;
  updated: string;
  registers: number;
  regional: number;
  projects: number;
};

export function Hero({ d }: { d: HeroData }) {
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
        <Form className="searchbox" method="get" action="/projects" role="search">
          <label>
            <span className="sr-only">Find a project</span>
            <input type="search" name="q" placeholder="Find a project by name or developer" />
          </label>
          <button type="submit" className="button primary">
            Search
          </button>
        </Form>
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

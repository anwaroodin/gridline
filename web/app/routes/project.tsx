// One project: /project?id=GL-XXXXXXXX. Built as one empty page; the browser loads the
// project from its file in /data/projects (about 45 kB gzipped, shared with 1 in 32 projects).
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Locator } from "~/components/Locator";
import { day, due, label } from "~/lib/format";
import { changeLog, evidence, how, lanes, shard, type Project } from "~/lib/project";
import { LISTS } from "~/lib/search";
import { useJson } from "~/lib/useJson";

export const meta = () => [{ title: "Project · Gridline" }];

export default function ProjectPage() {
  const [params] = useSearchParams();
  // the page is built with no project: read the address only once in the browser, so the
  // first render matches the built HTML
  const [id, setId] = useState<string | null>(null);
  useEffect(() => setId(params.get("id")?.trim().toUpperCase() ?? ""), [params]);
  const valid = !!id && /^GL-[A-Z2-7]{8}$/.test(id);
  const { data, error } = useJson<Project[]>(valid ? shard(id!) : null);
  const p = data?.find((x) => x.project_id === id);
  useEffect(() => {
    if (p) document.title = `${p.name ?? p.project_id} · Gridline`;
  }, [p]);

  if (id === null || (valid && !data && !error)) {
    return (
      <div className="page">
        <p className="hint" role="status">
          Loading the project…
        </p>
        <noscript>
          <p>This page needs JavaScript. Every project is in the data download.</p>
        </noscript>
      </div>
    );
  }
  if (!p) {
    return (
      <div className="page">
        <h1>Project not found</h1>
        <p>
          {error
            ? `The project failed to load (${error}).`
            : `There is no project ${id ? `with the ID ${id}` : "at this address"}.`}{" "}
          <Link to="/projects">Search the projects</Link>
        </p>
      </div>
    );
  }
  return <Detail p={p} />;
}

const list = (r: string) => LISTS[r] ?? r;

function Detail({ p }: { p: Project }) {
  const today = new Date().toISOString().slice(0, 10);
  const time = lanes(p, today);
  const log = changeLog(p.events);
  const facts: [string, React.ReactNode][] = [
    ["Technology", label(p.technology)],
    ["Size", p.mw_total === null ? "–" : `${p.mw_total.toLocaleString("en-GB")} MW`],
    ["Status", p.live ? label(p.status ?? "–") : "No longer on any list"],
    ["Gate", p.gate ?? "–"],
    ["Due to connect", p.effective_from ? due(p.effective_from) : "–"],
    ["Developer", p.developer ?? "–"],
    ["Area", <Link to={`/projects?area=${encodeURIComponent(p.area)}`}>{p.area}</Link>],
    ["First listed", day(p.first_seen)],
  ];
  const years = [];
  for (let y = Number(time.start.slice(0, 4)) + 1; y <= Number(today.slice(0, 4)); y++) {
    years.push(y);
  }
  const at = (iso: string) =>
    (Date.parse(iso) - Date.parse(time.start)) / (Date.parse(today) - Date.parse(time.start));

  return (
    <div className="page wide project">
      <p className="crumb">
        <Link to="/projects">Projects</Link> / <span className="mono">{p.project_id}</span>
      </p>
      <h1>{p.name ?? p.project_id}</h1>
      {p.overdue && (
        <p className="flag" role="note">
          <strong>A date to connect has passed.</strong> Its list gives a date that is now
          behind us, and the project is still waiting to connect. See "Due" below.
        </p>
      )}
      <dl className="facts-grid">
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>

      <h2>Where it appears</h2>
      <p>
        Each row below is one entry on a published list. Gridline links them under one ID,
        so the project is counted once.
      </p>
      <div className="tbl">
        <table>
          <thead>
            <tr>
              <th scope="col">List</th>
              <th scope="col">Listed as</th>
              <th scope="col" className="num">
                MW
              </th>
              <th scope="col">Status</th>
              <th scope="col">Due</th>
              <th scope="col">On the list</th>
              <th scope="col">How it is linked</th>
            </tr>
          </thead>
          <tbody>
            {time.lanes.map(({ row, bars }) => {
              const v = bars[bars.length - 1]?.v;
              return (
                <tr key={`${row.register}|${row.key}`}>
                  <th scope="row">
                    {list(row.register)}
                    {row.source_id && <small className="mono">{row.source_id}</small>}
                    {v?.stage && <small>Stage {v.stage}</small>}
                  </th>
                  <td>
                    {v?.project_name ?? "–"}
                    {v?.customer_name && <small>{v.customer_name}</small>}
                  </td>
                  <td className="num">{v?.mw_total?.toLocaleString("en-GB") ?? "–"}</td>
                  <td>{v?.status ? label(v.status) : "–"}</td>
                  <td className="nowrap">{v?.effective_from ? due(v.effective_from) : "–"}</td>
                  <td className="nowrap">
                    {bars.length ? day(bars[0].v.valid_from) : "–"} to{" "}
                    {v && v.valid_to ? day(v.valid_to) : "now"}
                  </td>
                  <td>
                    {how(row)}
                    {row.method !== "id" && row.evidence && <small>{evidence(row.evidence)}</small>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <h2>Timeline</h2>
      <p>
        When each row was on its list. Pale stretches come from older regional files with no
        row IDs, matched by name, so they are probable rather than certain.
      </p>
      <div className="timeline" role="img" aria-label="Periods on each list; the same dates are in the table above">
        {time.lanes.map(({ row, bars }) => (
          <div className="lane" key={`${row.register}|${row.key}`}>
            <span className="lane-name">{list(row.register)}</span>
            <span className="lane-track">
              {bars.map(({ v, from, to }) => (
                <span
                  key={v.valid_from}
                  className={v.low_confidence ? "seg probable" : "seg"}
                  style={{ left: `${from * 100}%`, width: `${Math.max((to - from) * 100, 0.6)}%` }}
                  title={`${day(v.valid_from)} to ${v.valid_to ? day(v.valid_to) : "now"}: ${
                    v.mw_total ?? "?"
                  } MW, ${v.status ?? "no status"}${v.effective_from ? `, due ${due(v.effective_from)}` : ""}`}
                />
              ))}
            </span>
          </div>
        ))}
        <div className="lane axis" aria-hidden="true">
          <span className="lane-name" />
          <span className="lane-track">
            <span style={{ left: 0 }}>{due(time.start)}</span>
            {years.map((y) => {
              const x = at(`${y}-01-01`);
              return x > 0.08 && x < 0.92 ? (
                <span key={y} style={{ left: `${x * 100}%` }}>
                  {y}
                </span>
              ) : null;
            })}
            <span style={{ right: 0 }}>Now</span>
          </span>
        </div>
      </div>

      <h2>Changes</h2>
      {log.length ? (
        <ol className="log">
          {log.map((e, i) => (
            <li key={i}>
              <span className="nowrap">{day(e.date)}</span>
              <span>{list(e.register)}</span>
              <span>
                {e.probably && <strong className="probably">Probably: </strong>}
                {e.text}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p>No changes since it was first listed.</p>
      )}
      {log.some((e) => e.probably) && (
        <p className="hint">
          "Probably" marks a change seen in an older regional file with no row IDs, where
          Gridline matched rows by name, place and size between releases.
        </p>
      )}

      {p.repd?.map((r) => (
        <section key={r.ref_id}>
          <h2>Planning database</h2>
          <div className="repd">
            <div>
              <p>
                The government's Renewable Energy Planning Database lists it as{" "}
                <strong>{r.name ?? r.ref_id}</strong> (ref {r.ref_id}), matched by name, size
                and country.
              </p>
              <dl className="facts-grid">
                {(
                  [
                    ["Planning status", r.status ?? "Not given"],
                    ["Building started", r.under_construction ? day(r.under_construction) : "Not recorded"],
                    ["Operating since", r.operational ? day(r.operational) : "Not recorded"],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </div>
            {r.x !== null && r.y !== null && (
              <Locator x={r.x} y={r.y} label={`Where ${r.name ?? "it"} is in Great Britain`} />
            )}
          </div>
        </section>
      ))}

      {p.possible.length > 0 && (
        <>
          <h2>Possibly the same project</h2>
          <p>Close matches that aren't certain enough to link.</p>
          <ul>
            {p.possible.map((m) => (
              <li key={m.other}>
                <Link to={`/project?id=${m.other}`}>{m.other_name ?? m.other}</Link>
                {m.probability !== null && `, ${Math.round(m.probability * 100)}% likely`}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

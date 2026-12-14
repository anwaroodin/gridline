// Search and filter every project. The page is built empty; the browser fetches the index
// (about 270 kB gzipped) and filters it as you type. Filters live in the address.
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { due, label } from "~/lib/format";
import {
  csv,
  decode,
  fromParams,
  LISTS,
  search,
  values,
  type Filters,
  type Hit,
  type Index,
} from "~/lib/search";
import { useJson } from "~/lib/useJson";

export const meta = () => [
  { title: "Projects · Gridline" },
  {
    name: "description",
    content:
      "Search every project on Britain's national and regional grid connection lists by name, developer, technology, area, size, status and connection date.",
  },
];

const PAGE = 100;

export default function Projects() {
  const { data, error } = useJson<Index>("/data/search.json");
  const hits = useMemo(() => (data ? decode(data) : null), [data]);
  return (
    <div className="page wide">
      <h1>Projects</h1>
      <p>
        Every project on the national and regional lists, each under one Gridline ID however
        many lists it is on. Filter, then download what you see.
      </p>
      {hits ? (
        <Results hits={hits} />
      ) : (
        <p className="hint" role="status">
          {error ? `The project list failed to load (${error}).` : "Loading projects…"}
        </p>
      )}
      <noscript>
        <p>Searching needs JavaScript. The full list is in the data download.</p>
      </noscript>
    </div>
  );
}

function Results({ hits }: { hits: Hit[] }) {
  const [params, setParams] = useSearchParams();
  const f = fromParams(params);
  const [shown, setShown] = useState(PAGE);
  const found = useMemo(() => search(hits, fromParams(params)), [hits, params]);
  const opts = useMemo(
    () => ({
      technology: values(hits, "technology"),
      area: values(hits, "area"),
      status: values(hits, "status"),
    }),
    [hits],
  );

  const set = (k: keyof Filters, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    setParams(next, { replace: true, preventScrollReset: true });
    setShown(PAGE);
  };
  const download = () => {
    const url = URL.createObjectURL(new Blob([csv(found)], { type: "text/csv" }));
    const a = Object.assign(document.createElement("a"), {
      href: url,
      download: "gridline-projects.csv",
    });
    a.click();
    URL.revokeObjectURL(url);
  };
  const select = (k: keyof Filters, name: string, options: [string, string][], any = "Any") => (
    <label>
      <span>{name}</span>
      <select value={f[k] ?? ""} onChange={(e) => set(k, e.target.value)}>
        <option value="">{any}</option>
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
  const number = (k: keyof Filters, name: string, placeholder: string) => (
    <label>
      <span>{name}</span>
      <input
        type="number"
        inputMode="numeric"
        min={0}
        placeholder={placeholder}
        value={f[k] ?? ""}
        onChange={(e) => set(k, e.target.value)}
      />
    </label>
  );
  const check = (k: keyof Filters, text: string) => (
    <label className="check">
      <input type="checkbox" checked={!!f[k]} onChange={(e) => set(k, e.target.checked ? "1" : "")} />
      {text}
    </label>
  );

  return (
    <>
      <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
        <label className="q">
          <span>Name, developer or Gridline ID</span>
          <input type="search" value={f.q ?? ""} onChange={(e) => set("q", e.target.value)} autoFocus={!!f.q} />
        </label>
        {select("tech", "Technology", opts.technology.map((t) => [t, label(t)]))}
        {select("area", "Area", opts.area.map((a) => [a, a]))}
        {select("status", "Status", opts.status.map((s) => [s, label(s)]))}
        {select("list", "On list", [["two", "Two lists"], ...Object.entries(LISTS)])}
        {number("min", "Min MW", "0")}
        {number("max", "Max MW", "any")}
        {number("from", "Due from (year)", "any")}
        {number("to", "Due by (year)", "any")}
        {select("sort", "Sort by", [["name", "Name"], ["date", "Date due"]], "Size")}
        <div className="checks">
          {check("overdue", "Date to connect has passed")}
          {check("gone", "Include projects no longer on any list")}
        </div>
      </form>

      <div className="found">
        <p role="status">
          <strong>{found.length.toLocaleString("en-GB")}</strong> of{" "}
          {hits.length.toLocaleString("en-GB")} projects
          {params.size > 0 && (
            <>
              {" · "}
              <Link to="/projects" replace>
                Clear filters
              </Link>
            </>
          )}
        </p>
        <button type="button" className="button" onClick={download} disabled={!found.length}>
          Download CSV
        </button>
      </div>

      <div className="tbl">
        <table className="hits">
          <thead>
            <tr>
              <th scope="col">Project</th>
              <th scope="col">Developer</th>
              <th scope="col">Technology</th>
              <th scope="col" className="num">
                MW
              </th>
              <th scope="col">Status</th>
              <th scope="col">Due to connect</th>
              <th scope="col">Lists</th>
            </tr>
          </thead>
          <tbody>
            {found.slice(0, shown).map((h) => (
              <tr key={h.project_id}>
                <th scope="row">
                  <Link to={`/project?id=${h.project_id}`}>{h.name ?? h.project_id}</Link>
                  <small>{h.area}</small>
                </th>
                <td>{h.developer ?? "–"}</td>
                <td>{label(h.technology)}</td>
                <td className="num">{h.mw_total?.toLocaleString("en-GB") ?? "–"}</td>
                <td>
                  {h.live ? label(h.status ?? "–") : "No longer listed"}
                  {h.gate && <small>Gate {h.gate}</small>}
                </td>
                <td className="nowrap">
                  {h.effective_from ? due(h.effective_from) : "–"}
                  {h.overdue && <small className="late">date passed</small>}
                </td>
                <td>
                  {h.registers
                    .split(";")
                    .map((r) => LISTS[r] ?? r)
                    .join(", ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {found.length > shown && (
        <button type="button" className="button" onClick={() => setShown(shown + PAGE)}>
          Show {Math.min(PAGE, found.length - shown)} more
        </button>
      )}
    </>
  );
}

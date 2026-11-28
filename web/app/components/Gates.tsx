// "Ready to build, or not yet": the gate bar and its key for one month and network.
import { gwRange, monthName } from "~/lib/format";
import { GATES, groupBy, type Row, type View } from "~/lib/queue";

const GATE_TEXT: Record<string, { name: string; text: string }> = {
  "2": { name: "Gate 2", text: "Shown they are ready; they keep their place." },
  "1": { name: "Gate 1", text: "Not ready yet, so no firm connection date." },
  blank: { name: "Not yet sorted", text: "On the national list without a gate." },
  regional: { name: "Regional lists", text: "These lists don't record a gate." },
};

type Props = { rows: Row[]; view: View; month: string };

export function Gates({ rows, view, month }: Props) {
  const byGate = groupBy(rows, (r) => r.gate);
  const gates = GATES.filter((g) => byGate.has(g));
  return (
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
          {monthName(month)}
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
  );
}

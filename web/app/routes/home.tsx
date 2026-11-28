import { Explorer } from "~/components/Explorer";
import { Hero } from "~/components/Hero";
import { HowItWorks } from "~/components/HowItWorks";
import { latest, projectCount, queue, registers } from "~/lib/data.server";
import { sum } from "~/lib/format";
import { slim, totals } from "~/lib/queue";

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

export default function Home({ loaderData: d }: Route.ComponentProps) {
  return (
    <>
      <Hero d={d} />
      <Explorer rows={d.rows} latest={d.month} />
      <HowItWorks />
    </>
  );
}

// npm test
import assert from "node:assert/strict";
import { test } from "node:test";

import { areaOf, drawn, groupBy, months, pick, slim } from "./queue.ts";
import type { QueueRow } from "./types.ts";

const row = (o: Partial<QueueRow>): QueueRow => ({
  month: "2026-11-01",
  technology: "solar",
  area: "North Scotland",
  connection: "local network",
  gate: "regional",
  rows: 1,
  naive_mw: 10,
  staged_mw: 10,
  once_certain_mw: 10,
  once_possible_mw: 10,
  coverage: "tec,ssen",
  partial: true,
  ...o,
});

test("every DNO area is drawn as a queue area in both views", () => {
  const codes = "ABCDEFGHJKLMNP".split("").map((c) => `_${c}`);
  for (const c of codes) assert.ok(areaOf(c, "local network"), c);
  assert.equal(areaOf("_F", "local network"), areaOf("_M", "local network"));
  assert.equal(areaOf("_P", "national grid"), "North Scotland");
  assert.equal(areaOf("_C", "national grid"), "England and Wales, transmission");
  assert.equal(drawn("local network").size, 8);
  assert.ok(!drawn("national grid").has("Offshore"));
});

test("low and high ends, grouped by area for one month and view", () => {
  const rows = slim([
    row({ once_certain_mw: 50.04, once_possible_mw: 20 }), // a possible match takes 30 off
    row({ technology: "battery", partial: false }),
    row({ area: "Northern Powergrid area", partial: false }),
    row({ connection: "national grid", gate: "2" }),
    row({ month: "2026-10-01" }),
  ]);
  assert.deepEqual(months(rows), ["2026-10-01", "2026-11-01"]);
  const by = groupBy(pick(rows, "2026-11-01", "local network"), (r) => r.area);
  assert.deepEqual(by.get("North Scotland"), {
    low: 30,
    high: 60,
    naive: 20,
    partial: true,
  });
  assert.equal(by.get("Northern Powergrid area")?.partial, false);
  assert.equal(by.size, 2);
});

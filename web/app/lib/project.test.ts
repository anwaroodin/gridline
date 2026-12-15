// npm test
import assert from "node:assert/strict";
import { test } from "node:test";

import { changeLog, describe, evidence, how, lanes, shard, type Event, type Project } from "./project.ts";

const ev = (o: Partial<Event>): Event => ({
  register: "ssen",
  published: "2024-01-15",
  key: "n:farm",
  event_type: "added",
  field: null,
  old_value: null,
  new_value: null,
  days: null,
  low_confidence: false,
  ...o,
});

test("a leave and return under one key is one entry", () => {
  const log = changeLog([
    ev({ event_type: "removed_from_register", published: "2024-03-15", low_confidence: true }),
    ev({ event_type: "added", published: "2024-06-15", low_confidence: true }),
    ev({ event_type: "capacity_changed", published: "2024-09-15", old_value: "27.0", new_value: "30.0" }),
    ev({ event_type: "withdrawn", register: "tec", key: "X|", published: "2024-10-01" }),
  ]);
  assert.deepEqual(
    log.map((e) => [e.date, e.text, e.probably]),
    [
      ["2024-10-01", "Left the list", false],
      ["2024-09-15", "Size changed from 27 MW to 30 MW", false],
      ["2024-03-15", "Off the list from Mar 2024 until Jun 2024, possibly a matching gap", true],
    ],
  );
});

test("events in plain words", () => {
  const slip = ev({ event_type: "date_slipped", old_value: "2028-04-16", new_value: "2031-11-25", days: 1319 });
  assert.equal(describe(slip), "Date to connect moved from Apr 2028 to Nov 2031, 43 months later");
  assert.equal(describe(ev({ event_type: "gate_assigned", new_value: "2" })), "Put in Gate 2");
  assert.equal(
    how({ register: "ssen", key: "k", source_id: null, method: "rule", confidence: 0.9, evidence: "" }),
    "Matched by name, place and size, 90% likely",
  );
  assert.equal(shard("GL-4HWHREX6"), "/data/projects/4.json");
});

test("lanes place each period between the first release and the end", () => {
  const v = (register: string, from: string, to: string | null) =>
    ({ register, key: "k", valid_from: from, valid_to: to }) as Project["versions"][number];
  const p = {
    rows: [
      { register: "ssen", key: "k" },
      { register: "tec", key: "k" },
    ],
    versions: [v("ssen", "2024-01-01", "2025-01-01"), v("tec", "2025-01-01", null)],
  } as Project;
  const { start, lanes: ls } = lanes(p, "2026-01-01");
  assert.equal(start, "2024-01-01");
  const round = (x: number) => Math.round(x * 100) / 100;
  assert.deepEqual(
    ls.map((l) => l.bars.map((b) => [round(b.from), round(b.to)])),
    [[[0, 0.5]], [[0.5, 1]]],
  );
});

test("saved model answers read as an automatic check", () => {
  assert.equal(
    evidence("rules 7.0 (name 1.00; same GSP); Jev P(same) 0.84"),
    "rules 7.0 (name 1.00; same GSP); automatic check 84%",
  );
  assert.equal(evidence("rules 9.0 (name 1.00)"), "rules 9.0 (name 1.00)");
});

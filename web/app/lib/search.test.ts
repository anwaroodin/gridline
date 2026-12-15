// npm test
import assert from "node:assert/strict";
import { test } from "node:test";

import { csv, decode, fromParams, search, type Hit } from "./search.ts";

const hit = (o: Partial<Hit>): Hit => ({
  project_id: "GL-AAAAAAAA",
  name: "Bilbo Farm",
  developer: "LEL Bilbo Solar Ltd",
  technology: "solar",
  mw_total: 67.1,
  status: "Consents Approved",
  gate: "2",
  effective_from: "2033-10-31",
  area: "North Scotland",
  registers: "ssen;tec",
  live: true,
  overdue: false,
  ...o,
});

const hits = [
  hit({}),
  hit({ project_id: "GL-B", name: "Big Battery", developer: null, technology: "battery", mw_total: 300, registers: "tec", effective_from: null }),
  hit({ project_id: "GL-C", name: "Old Farm", developer: null, live: false, registers: "npg" }),
  hit({ project_id: "GL-D", name: "Late, \"Wind\"", developer: null, technology: "onshore wind", mw_total: 5, overdue: true, effective_from: "2025-03-01", registers: "ukpn" }),
];
const ids = (f: string) => search(hits, fromParams(new URLSearchParams(f))).map((h) => h.project_id);

test("decode turns index rows into objects", () => {
  assert.deepEqual(decode({ columns: ["project_id", "live"], rows: [["GL-X", true]] }), [
    { project_id: "GL-X", live: true },
  ]);
});

test("filters from the address, largest first by default", () => {
  assert.deepEqual(ids(""), ["GL-B", "GL-AAAAAAAA", "GL-D"]); // gone projects hidden
  assert.deepEqual(ids("gone=1&sort=name"), ["GL-B", "GL-AAAAAAAA", "GL-D", "GL-C"]);
  assert.deepEqual(ids("q=bilbo%20lel"), ["GL-AAAAAAAA"]); // every word, name or developer
  assert.deepEqual(ids("q=gl-b"), ["GL-B"]);
  assert.deepEqual(ids("tech=battery"), ["GL-B"]);
  assert.deepEqual(ids("list=two"), ["GL-AAAAAAAA"]);
  assert.deepEqual(ids("list=tec"), ["GL-B", "GL-AAAAAAAA"]);
  assert.deepEqual(ids("min=10&max=100"), ["GL-AAAAAAAA"]);
  assert.deepEqual(ids("from=2030"), ["GL-AAAAAAAA"]); // undated projects drop out
  assert.deepEqual(ids("to=2030"), ["GL-D"]);
  assert.deepEqual(ids("overdue=1"), ["GL-D"]);
  assert.deepEqual(ids("sort=date"), ["GL-D", "GL-AAAAAAAA", "GL-B"]); // undated last
  assert.deepEqual(ids("min=abc"), ids("")); // a bad number is ignored
});

test("CSV quotes what needs quoting", () => {
  const lines = csv([hits[3]]).split("\r\n");
  assert.equal(lines.length, 2);
  assert.ok(lines[0].startsWith("project_id,name,developer"));
  assert.ok(lines[1].startsWith('GL-D,"Late, ""Wind""",'));
});

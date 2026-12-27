import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { forecast, estimate } from "../src/client";
const data = JSON.parse(fs.readFileSync("../backend/var/console.json", "utf8"));
const cases = JSON.parse(
  fs.readFileSync("../backend/golden/cases.json", "utf8"),
);
Date.now = () => Date.parse("2026-01-01T00:00:00Z");
for (const c of cases)
  test(c.id, () => {
    const s = forecast(data, c.input);
    assert.equal(s.band, c.band);
    assert.deepEqual(s.triggers, c.triggers);
    if (c.bounds)
      assert.ok(s.probability! >= c.bounds[0] && s.probability! <= c.bounds[1]);
  });
test("queue arithmetic", () =>
  assert.deepEqual(
    estimate(
      [
        [0.35, 1, "A", 1],
        [0.1, 1, "A", 1],
      ],
      0.35,
    ),
    ["1 / 2", "50.0% (1/2)", "100.0% (1/1)"],
  ));

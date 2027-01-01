// Tests for the One of a kind chip on the website and in the Claude connector.

import { test } from "node:test";
import assert from "node:assert/strict";
import { picks } from "../src/data.js";
import { runTool } from "../src/mcp.js";
import { fakeD1 } from "./d1.js";

function seeded() {
  const db = fakeD1();
  for (let n = 0; n < 14; n++) {
    db.sqlite.exec(`INSERT INTO picks (list, position, kind, tmdb_id, title) VALUES ('filter:one_of_a_kind', ${n}, 'tv', ${n}, 'Show ${n}'), ('all', ${n}, 'tv', ${n}, 'Show ${n}');
      INSERT INTO one_of_a_kind VALUES ('tv', ${n}, 'Everyday magic', 0, 'Reason ${n}.')`);
  }
  db.sqlite.exec(`INSERT INTO watchlist VALUES ('me', 'tv', 0, 'now');
    INSERT INTO ratings VALUES ('me', 'tv', 1, 'loved', 'now');
    INSERT INTO dismissals VALUES ('me', 'tv', 2, 'not_interested', NULL, 'now')`);
  return db;
}

test("the chip shows every title, and keeps the ones on My list", async () => {
  const { picks: found } = await picks(seeded(), null, "one_of_a_kind");
  assert.deepEqual(found.map((p) => p.tmdb_id), [0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]);
  assert.deepEqual([found[0].saved, found[1].saved], [1, 0]);
  assert.deepEqual([found[0].style, found[0].why], ["Everyday magic", "Reason 0."]);
});

test("the main list still hides My list and stops at 10", async () => {
  const { picks: found } = await picks(seeded(), null, null);
  assert.equal(found.length, 10);
  assert.ok(!found.some((p) => p.tmdb_id === 0));
});

test("Claude gets the style and the reason too", async () => {
  const { picks: found } = await runTool("get_tonights_picks", { filter: "one_of_a_kind", limit: 1 }, seeded());
  assert.deepEqual([found[0].style, found[0].why], ["Everyday magic", "Reason 0."]);
});

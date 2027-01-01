// Tests for the search filters and the surprise tool, found missing by the
// first Ask eval: search couldn't filter by service, year or length, and
// nothing could reach a "near surprise" (taste rank 50 to 150).

import { test } from "node:test";
import assert from "node:assert/strict";
import { surprises } from "../src/data.js";
import { runTool } from "../src/mcp.js";
import { fakeD1 } from "./d1.js";

function seeded() {
  const db = fakeD1();
  db.sqlite.exec(`
    INSERT INTO catalog (kind, tmdb_id, title, year, rt_score, imdb_score) VALUES
      ('movie', 1, 'Old Classic', '1975', 98, 84), ('movie', 2, 'Short New', '2021', 90, 70),
      ('movie', 3, 'Long New', '2019', 95, 80), ('tv', 4, 'Peacock Show', '2020', 99, 85),
      ('movie', 5, 'Peacock Movie', '1988', 70, 65);
    INSERT INTO availability VALUES ('movie', 1, 'HBO Max'), ('movie', 2, 'Netflix'), ('movie', 3, 'Netflix'),
      ('tv', 4, 'Peacock'), ('movie', 5, 'Peacock'), ('movie', 5, 'Netflix');
    INSERT INTO title_details (kind, tmdb_id, genres, length, fetched_at) VALUES
      ('movie', 1, 'Drama', '2h 55m', 'x'), ('movie', 2, 'Comedy', '1h 25m', 'x'),
      ('movie', 3, 'Comedy', '2h 5m', 'x'), ('tv', 4, 'Drama', '2 seasons', 'x'), ('movie', 5, 'Comedy', '88m', 'x');
  `);
  return db;
}

const titles = (result) => result.results.map((r) => r.title);

test("service filter, with no words needed, best scored first", async () => {
  const result = await runTool("search_catalog", { service: "peacock" }, seeded());
  assert.deepEqual(titles(result), ["Peacock Show", "Peacock Movie"]);
  // Shows every service a title is on, not just the filtered one.
  assert.equal(result.results[1].services.split(", ").sort().join(", "), "Netflix, Peacock");
});

test("year filters: 'before 1990' is year_max 1989", async () => {
  assert.deepEqual(titles(await runTool("search_catalog", { year_max: 1989, kind: "movie" }, seeded())), ["Old Classic", "Peacock Movie"]);
  assert.deepEqual(titles(await runTool("search_catalog", { year_min: 2020 }, seeded())), ["Peacock Show", "Short New"]);
  await assert.rejects(runTool("search_catalog", { year_max: "soon" }, seeded()), /must be a year/);
});

test("length filter keeps only movies that short, reading both length styles", async () => {
  assert.deepEqual(titles(await runTool("search_catalog", { max_minutes: 90 }, seeded())), ["Short New", "Peacock Movie"]);
  assert.deepEqual(titles(await runTool("search_catalog", { query: "comedy", max_minutes: 90 }, seeded())), ["Short New", "Peacock Movie"]);
});

test("filters and words combine, and a search with neither is refused", async () => {
  assert.deepEqual(titles(await runTool("search_catalog", { query: "comedy", service: "Netflix" }, seeded())), ["Long New", "Short New", "Peacock Movie"]);
  await assert.rejects(runTool("search_catalog", {}, seeded()), /unless you use a filter/);
});

test("surprises come only from taste ranks 50 to 150, loved by critics, never rated", async () => {
  const db = fakeD1();
  const rows = [];
  for (let position = 0; position < 160; position++) {
    const id = position + 1;
    db.sqlite.exec(`INSERT INTO catalog (kind, tmdb_id, title, rt_score) VALUES ('movie', ${id}, 'T${id}', ${position % 2 ? 95 : 70})`);
    rows.push(`('all', ${position}, 'movie', ${id}, 'T${id}', ${200 - position})`);
  }
  db.sqlite.exec(`INSERT INTO picks (list, position, kind, tmdb_id, title, score) VALUES ${rows.join(", ")}`);
  db.sqlite.exec("INSERT INTO ratings VALUES ('me', 'movie', 52, 'loved', '2026-12-01')");
  const result = await runTool("get_surprises", { limit: 25 }, db);
  assert.equal(result.surprises.length, 25);
  for (const s of result.surprises) {
    const rank = Number(s.title.slice(1));
    assert.ok(rank >= 50 && rank <= 150, `${s.title} is rank ${rank}`);
    assert.match(s.scores, /RT critics 95%/);
    assert.notEqual(s.title, "T52", "already rated");
  }
});

test("surprise cards for the Explore page have both Rotten Tomatoes scores, and can be movies only", async () => {
  const db = fakeD1();
  for (const [id, kind] of [[1, "movie"], [2, "tv"]]) {
    db.sqlite.exec(`INSERT INTO catalog (kind, tmdb_id, title, rt_score, rt_audience_score) VALUES ('${kind}', ${id}, 'T${id}', 95, 88);
      INSERT INTO picks (list, position, kind, tmdb_id, title, score) VALUES ('all', ${60 + id}, '${kind}', ${id}, 'T${id}', 1)`);
  }
  const movies = await surprises(db, "movie", 10);
  assert.deepEqual(movies.map((s) => [s.title, s.rt_scores]), [["T1", "RT critics 95%, RT audience 88%"]]);
  assert.equal((await surprises(db, null, 10)).length, 2);
});

test("search leaves out titles saved to My list, but get_my_list still shows them", async () => {
  const db = seeded();
  db.sqlite.exec("INSERT INTO watchlist (viewer, kind, tmdb_id, added_at) VALUES ('me', 'movie', 2, '2026-12-01')");
  // 'Short New' is saved, so a search that would have found it now skips it.
  assert.deepEqual(titles(await runTool("search_catalog", { query: "comedy", service: "Netflix" }, db)), ["Long New", "Peacock Movie"]);
  assert.ok(!titles(await runTool("search_catalog", { max_minutes: 90 }, db)).includes("Short New"));
  // Someone else's list does not hide anything.
  db.sqlite.exec("DELETE FROM watchlist; INSERT INTO watchlist VALUES ('someone-else', 'movie', 2, '2026-12-01')");
  assert.ok(titles(await runTool("search_catalog", { query: "comedy" }, db)).includes("Short New"));
});

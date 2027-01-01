// Tests for the Claude connector. Uses a real SQLite stand-in for D1.

import { test } from "node:test";
import assert from "node:assert/strict";
import { handleMcp, runTool, TOOLS } from "../src/mcp.js";
import { picks, watchlist } from "../src/data.js";
import { fakeD1 } from "./d1.js";

function seeded() {
  const db = fakeD1();
  db.sqlite.exec(`
    INSERT INTO catalog (kind, tmdb_id, title, year, rt_score, imdb_score) VALUES
      ('tv', 1, 'Quarterback', '2023', 100, 82), ('movie', 2, 'Summer of Soul', '2021', 99, 80),
      ('tv', 3, 'Slow Horses', '2022', 97, 82), ('movie', 4, 'Off Service', '2020', 90, 70);
    INSERT INTO availability VALUES ('tv', 1, 'Netflix'), ('movie', 2, 'Hulu'), ('tv', 3, 'Apple TV');
    INSERT INTO title_details (kind, tmdb_id, overview, genres, keywords, length, fetched_at) VALUES
      ('tv', 1, 'Three NFL quarterbacks, one season.', 'Documentary', 'nfl, american football', '1 season', 'x'),
      ('movie', 2, 'A lost concert film from 1969.', 'Documentary, Music', 'concert, music festival', '1h 58m', 'x'),
      ('tv', 3, 'Rejected spies stumble into a case.', 'Drama, Crime', 'spy, mi5', '4 seasons', 'x');
    INSERT INTO picks (list, position, kind, tmdb_id, title, year, services, reason, scores, score) VALUES
      ('all', 0, 'tv', 3, 'Slow Horses', '2022', 'Apple TV', 'Because you loved Breaking Bad', 'RT 97%', 170),
      ('all', 1, 'tv', 1, 'Quarterback', '2023', 'Netflix', 'Because you loved Hard Knocks', 'RT 100%', 160),
      ('filter:music', 0, 'movie', 2, 'Summer of Soul', '2021', 'Hulu', 'Highly rated on your services', 'RT 99%', 99);
    INSERT INTO titles VALUES ('tv', 9, 'Breaking Bad', '2008', NULL), ('tv', 8, 'Emily in Paris', '2020', NULL);
    INSERT INTO ratings VALUES ('me', 'tv', 9, 'loved', '2026-12-01'), ('me', 'tv', 8, 'bailed', '2026-12-02');
  `);
  return db;
}

async function call(db, body) {
  const response = await handleMcp(new Request("https://x/mcp/code", { method: "POST", body: JSON.stringify(body) }), db);
  return { status: response.status, body: response.status === 202 ? null : await response.json() };
}

test("initialize agrees on a protocol version and introduces the server", async () => {
  const { body } = await call(fakeD1(), { jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18" } });
  assert.equal(body.result.protocolVersion, "2025-06-18");
  assert.equal(body.result.serverInfo.name, "next-up");
  assert.ok(body.result.capabilities.tools);
  const unknown = await call(fakeD1(), { jsonrpc: "2.0", id: 2, method: "initialize", params: { protocolVersion: "1999-01-01" } });
  assert.equal(unknown.body.result.protocolVersion, "2025-11-25");
});

test("notifications get an empty 202, and only POST is accepted", async () => {
  assert.equal((await call(fakeD1(), { jsonrpc: "2.0", method: "notifications/initialized" })).status, 202);
  const get = await handleMcp(new Request("https://x/mcp/code"), fakeD1());
  assert.equal(get.status, 405);
});

test("tools/list names every tool, and read-only tools say so", async () => {
  const { body } = await call(fakeD1(), { jsonrpc: "2.0", id: 1, method: "tools/list" });
  const names = body.result.tools.map((t) => t.name);
  assert.deepEqual(names, ["get_tonights_picks", "search_catalog", "get_surprises", "get_my_taste", "get_my_list", "save_to_my_list", "rate_title"]);
  for (const tool of TOOLS) assert.equal(tool.annotations.readOnlyHint, !["save_to_my_list", "rate_title"].includes(tool.name));
});

test("bad requests get JSON-RPC errors", async () => {
  assert.equal((await call(fakeD1(), { jsonrpc: "2.0", id: 1, method: "nope" })).body.error.code, -32601);
  assert.equal((await call(fakeD1(), [{ jsonrpc: "2.0", id: 1, method: "ping" }])).body.error.code, -32600);
  assert.equal((await call(fakeD1(), { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "x" } })).body.error.code, -32602);
});

test("tonight's picks, in ranked order, with a filter", async () => {
  const db = seeded();
  assert.deepEqual((await runTool("get_tonights_picks", {}, db)).picks.map((p) => p.title), ["Slow Horses", "Quarterback"]);
  const music = await runTool("get_tonights_picks", { filter: "music" }, db);
  assert.deepEqual(music.picks.map((p) => p.title), ["Summer of Soul"]);
});

test("search matches every word across title, genres, keywords and description", async () => {
  const db = seeded();
  const docs = await runTool("search_catalog", { query: "music documentary" }, db);
  assert.deepEqual(docs.results.map((r) => r.title), ["Summer of Soul"]);
  const nfl = await runTool("search_catalog", { query: "NFL" }, db);
  assert.equal(nfl.results[0].title, "Quarterback");
  assert.equal(nfl.results[0].services, "Netflix");
  // Only titles on the services: Off Service has no availability row.
  assert.equal((await runTool("search_catalog", { query: "off service" }, db)).results.length, 0);
  assert.deepEqual((await runTool("search_catalog", { query: "documentary", kind: "movie" }, db)).results.map((r) => r.title), ["Summer of Soul"]);
});

test("taste lists loved and bailed titles", async () => {
  const taste = await runTool("get_my_taste", {}, seeded());
  assert.deepEqual(taste.loved, ["Breaking Bad"]);
  assert.deepEqual(taste.bailed, ["Emily in Paris"]);
});

test("save to My list, then rating it takes it off", async () => {
  const db = seeded();
  assert.equal((await runTool("save_to_my_list", { kind: "tv", tmdb_id: 3 }, db)).saved, "Slow Horses");
  assert.deepEqual((await runTool("get_my_list", {}, db)).my_list.map((t) => t.title), ["Slow Horses"]);
  await runTool("rate_title", { kind: "tv", tmdb_id: 3, rating: "loved" }, db);
  assert.deepEqual((await runTool("get_my_list", {}, db)).my_list, []);
  // Rated titles drop out of tonight's picks.
  assert.deepEqual((await runTool("get_tonights_picks", {}, db)).picks.map((p) => p.title), ["Quarterback"]);
});

test("tool mistakes come back as readable results, not crashes", async () => {
  const db = seeded();
  const { body } = await call(db, { jsonrpc: "2.0", id: 1, method: "tools/call",
    params: { name: "rate_title", arguments: { kind: "tv", tmdb_id: 3, rating: "amazing" } } });
  assert.equal(body.result.isError, true);
  assert.match(body.result.content[0].text, /loved, liked, meh or bailed/);
  const missing = await call(db, { jsonrpc: "2.0", id: 2, method: "tools/call",
    params: { name: "save_to_my_list", arguments: { kind: "tv", tmdb_id: 12345 } } });
  assert.match(missing.body.result.content[0].text, /isn't in Next Up/);
  const limit = await call(db, { jsonrpc: "2.0", id: 3, method: "tools/call",
    params: { name: "get_tonights_picks", arguments: { limit: 99 } } });
  assert.equal(limit.body.result.isError, true);
});

test("both Rotten Tomatoes scores reach Claude, from search and My list", async () => {
  const db = seeded();
  db.sqlite.exec(`
    UPDATE catalog SET rt_audience_score = 84, rt_checked_at = 'x' WHERE tmdb_id = 3;
    UPDATE catalog SET rt_score = NULL, rt_checked_at = 'x' WHERE tmdb_id = 1;`);
  await runTool("save_to_my_list", { kind: "tv", tmdb_id: 3 }, db);
  const { my_list: [saved] } = await runTool("get_my_list", {}, db);
  assert.equal(saved.scores, "RT critics 97%, RT audience 84%, IMDb 8.2");
  const { results: [found] } = await runTool("search_catalog", { query: "nfl" }, db);
  assert.equal(found.scores, "RT critics: no score, RT audience: no score, IMDb 8.2");
});

test("a big win is on the card, and the whole awards summary is in the details and reaches Claude", async () => {
  const db = seeded();
  db.sqlite.exec(`
    UPDATE catalog SET awards = 'Won 1 Primetime Emmy. 9 wins & 40 nominations total' WHERE tmdb_id = 3;
    UPDATE catalog SET awards = 'Nominated for 1 Primetime Emmy. 2 wins total' WHERE tmdb_id = 1;`);
  const [won, nominated] = (await picks(db, null, null)).picks;
  assert.equal(won.award, "Won 1 Primetime Emmy");
  assert.equal(won.awards, "Won 1 Primetime Emmy. 9 wins & 40 nominations total");
  assert.equal(nominated.award, null);
  assert.equal(nominated.awards, "Nominated for 1 Primetime Emmy. 2 wins total");
  await runTool("save_to_my_list", { kind: "tv", tmdb_id: 3 }, db);
  assert.equal((await watchlist(db)).items[0].award, "Won 1 Primetime Emmy");
  db.sqlite.exec("UPDATE catalog SET awards = 'Won 2 BAFTA 5 wins & 16 nominations total' WHERE tmdb_id = 3");
  assert.equal((await watchlist(db)).items[0].award, "Won 2 BAFTA");
  const { results: [found] } = await runTool("search_catalog", { query: "nfl" }, db);
  assert.match(found.awards, /^Nominated/);
});

test("cards for shows and movies carry only Rotten Tomatoes, and the full line has the rest", async () => {
  const db = seeded();
  db.sqlite.exec("UPDATE catalog SET rt_audience_score = 84, rt_checked_at = 'x' WHERE tmdb_id = 3");
  const [first] = (await picks(db, null, null)).picks;
  assert.equal(first.rt_scores, "RT critics 97%, RT audience 84%");
  assert.equal(first.scores, "RT critics 97%, RT audience 84%, IMDb 8.2");
  const [movie] = (await picks(db, null, "music")).picks;
  assert.equal(movie.rt_scores, "RT critics 99%, RT audience: not checked yet");
  await runTool("save_to_my_list", { kind: "tv", tmdb_id: 3 }, db);
  assert.equal((await watchlist(db)).items[0].rt_scores, "RT critics 97%, RT audience 84%");
});

// Tests for "Why I liked it": matching what's typed, and saving reasons.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { profile, reasonsFor, saveReasons, tasteWords } from "../src/data.js";
import { validateReasons } from "../src/logic.js";
import { runTool } from "../src/mcp.js";
import { fakeD1 } from "./d1.js";

// The matcher runs in the page, so typing gets instant answers. Take it from
// there, so the test checks the real thing and not a copy.
const page = readFileSync(new URL("../../next_up/static/index.html", import.meta.url), "utf8");
const source = page.split("// MATCHER START")[1].split("// MATCHER END")[0];
const { findWords } = new Function(`//${source}\nreturn { findWords };`)();

const words = [
  ["genre:Documentary", 90], ["genre:Science Fiction", 200], ["genre:Sci-Fi & Fantasy", 80], ["kw:sports documentary", 18],
  ["kw:heist", 22], ["kw:space opera", 10], ["kw:epic fantasy", 6], ["kw:war", 11], ["kw:car race", 4], ["kw:cartel", 6],
  ["kw:football (soccer)", 8], ["kw:american football", 9], ["kw:underdog", 5], ["kw:mobster", 3], ["kw:vikings (norsemen)", 6],
].map(([feature, titles]) => ({ feature, titles, label: feature.split(":")[1].toLowerCase() }));
const close = (typed) => findWords(typed, words).close.map((w) => w.label);
const exact = (typed) => findWords(typed, words).exact?.label;

test("a known word is found whatever its capitals, spaces or plural", () => {
  assert.equal(exact("Heist"), "heist");
  assert.equal(exact("heists"), "heist");
  assert.equal(exact(" space  OPERA "), "space opera");
  assert.equal(exact("spaceopera"), "space opera");
});

test("typos get suggestions, never an automatic fix", () => {
  for (const [typed, meant] of [["hiest", "heist"], ["documentry", "documentary"], ["sports documentery", "sports documentary"],
    ["epic fantsy", "epic fantasy"], ["undredog", "underdog"], ["amercan football", "american football"]]) {
    assert.equal(exact(typed), undefined, typed);
    assert.equal(close(typed)[0], meant, typed);
  }
});

test("part of a word or phrase finds the longer ones, most common first", () => {
  assert.deepEqual(close("football"), ["american football", "football (soccer)"]);
  assert.deepEqual(close("soccer"), ["football (soccer)"]);
  assert.deepEqual(close("viking"), ["vikings (norsemen)"]);
  assert.deepEqual(close("scifi"), ["sci-fi & fantasy"]);
});

test("short words and nonsense match nothing by accident", () => {
  assert.deepEqual(close("wat"), []);
  assert.deepEqual(close("xqzzt"), []);
  assert.deepEqual(close("!"), []);
});

function setUp() {
  const db = fakeD1();
  const add = (sql, ...values) => db.sqlite.prepare(sql).run(...values);
  words.forEach((w) => add("INSERT INTO taste_words VALUES (?, ?, ?)", w.feature, w.label, w.titles));
  add("INSERT INTO titles (kind, tmdb_id, title) VALUES ('tv', 1, 'Show 1'), ('tv', 2, 'Show 2')");
  add("INSERT INTO ratings VALUES ('me', 'tv', 1, 'loved', 'now'), ('me', 'tv', 2, 'bailed', 'now')");
  add(`INSERT INTO title_details (kind, tmdb_id, genres, keywords, fetched_at)
       VALUES ('tv', 1, 'Documentary', 'Underdog, car race, amused, sports documentary', 'now')`);
  return db;
}
const pick = (id, ...features) => validateReasons({ kind: "tv", tmdb_id: id, features });

test("suggestions put sub-genres first, broad genres last, and skip unknown words", async () => {
  const { ready, suggestions } = await reasonsFor(setUp(), "tv", 1);
  assert.equal(ready, true);
  assert.deepEqual(suggestions.map((s) => s.label), ["sports documentary", "car race", "underdog", "documentary"]);
});

test("before the first nightly run there's nothing to offer", async () => {
  assert.equal((await reasonsFor(fakeD1(), "tv", 1)).ready, false);
});

test("saving replaces the old reasons, and the profile and Claude see them", async () => {
  const db = setUp();
  await saveReasons(db, pick(1, "kw:underdog", "kw:heist"));
  await saveReasons(db, pick(1, "kw:underdog"));
  assert.deepEqual((await reasonsFor(db, "tv", 1)).chosen, [{ feature: "kw:underdog", label: "underdog" }]);
  const body = await profile(db);
  assert.deepEqual(body.reasons, [{ feature: "kw:underdog", titles: 1, label: "underdog" }]);
  assert.equal(body.taste[0].has_reasons, 1);
  assert.deepEqual((await runTool("get_my_taste", {}, db)).says_they_like, ["underdog"]);
});

test("a misspelled word can't be saved, even if the page sends it", async () => {
  const db = setUp();
  await saveReasons(db, pick(1, "kw:heist"));
  await assert.rejects(saveReasons(db, pick(1, "kw:hiest")), /doesn't know "hiest"/);
  assert.equal((await reasonsFor(db, "tv", 1)).chosen[0].label, "heist");
});

test("a saved word that later drops off the list can still be kept", async () => {
  const db = setUp();
  await saveReasons(db, pick(1, "kw:heist"));
  db.sqlite.exec("DELETE FROM taste_words WHERE feature = 'kw:heist'");
  await saveReasons(db, pick(1, "kw:heist", "kw:war"));
  assert.equal((await reasonsFor(db, "tv", 1)).chosen.length, 2);
});

test("only loved and liked titles take reasons", async () => {
  await assert.rejects(saveReasons(setUp(), pick(2, "kw:heist")), /Loved or Liked/);
});

test("reason requests are checked", () => {
  assert.throws(() => pick(1, "heist"), /Reasons must be/);
  assert.throws(() => pick(1, ...Array.from({ length: 11 }, (_, n) => `kw:w${n}`)), /10 at most/);
  assert.throws(() => validateReasons({ kind: "tv", features: [] }), /Which title/);
});

test("the word list is most common first", async () => {
  assert.equal((await tasteWords(setUp())).words[0].label, "science fiction");
});

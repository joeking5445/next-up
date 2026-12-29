// Tests for the taste web: which themes get in, and how the page lays them out.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildWeb, tasteWeb } from "../src/web.js";
import { fakeD1 } from "./d1.js";

const page = readFileSync(new URL("../../next_up/static/index.html", import.meta.url), "utf8");
const source = page.split("// WEB MATH START")[1].split("// WEB MATH END")[0];
const { sharedLinks, circleOrder, twoLines } = new Function(`//${source}\nreturn { sharedLinks, circleOrder, twoLines };`)();

let id = 0;
const title = (rating, genres, keywords, reasons = []) => ({ kind: "tv", tmdb_id: ++id, title: `Show ${id}`, year: "2020", rating, genres, keywords, reasons });
const word = (feature, titles = 10) => ({ feature, titles });
const labels = (web) => web.themes.map((theme) => theme.label);

test("a theme needs two liked titles, and disliked ones count against it", () => {
  const words = [word("kw:heist"), word("kw:space"), word("kw:zombie")];
  const rated = [title("loved", "", "Heist, space"), title("liked", "", "heist, zombie"),
    title("liked", "", "zombie"), title("bailed", "", "zombie")];
  const web = buildWeb(rated, words, 1000);
  assert.deepEqual(labels(web), ["heist"]);
  assert.deepEqual(web.themes[0].titles, [0, 1]);
  assert.deepEqual(web.titles.map((t) => t.rating), ["loved", "liked"]);
});

test("words off the known list never show, unless you chose them", () => {
  const rated = [title("loved", "", "suicide, heist", ["kw:heist"]), title("loved", "", "suicide")];
  assert.deepEqual(labels(buildWeb(rated, [], 1000)), ["heist"]);
});

test("what you said you like gets a place, even with one title", () => {
  const rated = [title("liked", "", "", ["kw:noir"]), ...Array.from({ length: 9 }, () => title("loved", "Drama", "nfl"))];
  const web = buildWeb(rated, [word("kw:noir"), word("genre:Drama", 400), word("kw:nfl")], 1000, 2);
  assert.deepEqual(web.themes.map((t) => [t.label, t.said]), [["nfl", false], ["noir", true]]);
});

test("a reason stops counting once the title is rated down", () => {
  assert.deepEqual(buildWeb([title("meh", "", "heist", ["kw:heist"])], [word("kw:heist")], 1000).themes, []);
});

test("two names for the same titles make one theme", () => {
  const rated = [title("loved", "", "hobbit, elves"), title("loved", "", "hobbit, elves"), title("loved", "", "nfl"), title("loved", "", "nfl")];
  assert.deepEqual(labels(buildWeb(rated, [word("kw:hobbit", 3), word("kw:elves", 9), word("kw:nfl", 5)], 1000)), ["hobbit", "nfl"]);
});

test("the web is read from the database, reasons included", async () => {
  const db = fakeD1();
  const add = (sql) => db.sqlite.prepare(sql).run();
  assert.deepEqual(await tasteWeb(db), { themes: [], titles: [] });
  add("INSERT INTO titles (kind, tmdb_id, title) VALUES ('tv', 1, 'Show 1'), ('movie', 1, 'Movie 1'), ('tv', 3, 'Show 3')");
  add("INSERT INTO ratings VALUES ('me', 'tv', 1, 'loved', 'now'), ('me', 'movie', 1, 'liked', 'now'), ('me', 'tv', 3, 'not_seen', 'now')");
  add("INSERT INTO title_details (kind, tmdb_id, genres, keywords, fetched_at) VALUES ('tv', 1, 'Drama', 'heist', 'now'), ('movie', 1, 'Comedy', 'heist', 'now')");
  add("INSERT INTO taste_words VALUES ('kw:heist', 'heist', 4), ('genre:Comedy', 'comedy', 9)");
  add("INSERT INTO catalog (kind, tmdb_id, title) VALUES " + Array.from({ length: 50 }, (_, n) => `('tv', ${n}, 'T')`).join(", "));
  add("INSERT INTO rating_reasons VALUES ('me', 'movie', 1, 'genre:Comedy', 'now')");
  const web = await tasteWeb(db);
  assert.deepEqual(web.themes.map((t) => [t.label, t.said, t.titles.map((i) => web.titles[i].title)]),
    [["heist", false, ["Show 1", "Movie 1"]], ["comedy", true, ["Movie 1"]]]);
});

test("lines join themes that share titles, and those themes sit together", () => {
  const themes = [{ titles: [1, 2, 3] }, { titles: [9] }, { titles: [2, 3] }, { titles: [3, 9] }];
  const links = sharedLinks(themes);
  assert.deepEqual(links[0], { a: 0, b: 2, shared: 2 });
  assert.equal(links.length, 4);
  assert.deepEqual(circleOrder(4, links), [0, 2, 3, 1]);
});

test("long names split near the middle", () => {
  assert.deepEqual(twoLines("war"), ["war"]);
  assert.deepEqual(twoLines("sports documentary"), ["sports", "documentary"]);
  assert.deepEqual(twoLines("documentaries"), ["documentaries"]);
});

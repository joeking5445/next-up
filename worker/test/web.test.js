// Tests for the taste web: which ring a theme lands on, and how the page
// lays the rings out.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildWeb, farLinks, starters, tasteWeb } from "../src/web.js";
import { fakeD1 } from "./d1.js";

const page = readFileSync(new URL("../../next_up/static/index.html", import.meta.url), "utf8");
const source = page.split("// WEB MATH START")[1].split("// WEB MATH END")[0];
const { placeThemes, overlapArea, twoLines, WEB, RINGS } = new Function(
  `//${source}\nreturn { placeThemes, overlapArea, twoLines, WEB, RINGS };`)();

let id = 0;
const title = (rating, genres, keywords = "", reasons = []) => ({ kind: "tv", tmdb_id: ++id, title: `Show ${id}`, year: "2020", rating, genres, keywords, reasons });
const many = (n, ...args) => Array.from({ length: n }, () => title(...args));
const word = (feature, titles = 20) => ({ feature, titles });
const ringOf = (web, label) => web.themes.find((theme) => theme.label === label)?.ring;

test("the more you like a theme, the closer it is", () => {
  const rated = [...many(5, "loved", "War"), ...many(7, "liked", "Crime"), ...many(3, "meh", "Mystery")];
  const web = buildWeb(rated, [word("genre:War"), word("genre:Crime"), word("genre:Mystery"), word("genre:Western"), word("genre:Music", 4)]);
  assert.equal(ringOf(web, "war"), 0);
  assert.equal(ringOf(web, "crime"), 1);
  assert.equal(ringOf(web, "mystery"), 2);
  // Plenty on your services and none rated, against too few to matter.
  assert.equal(ringOf(web, "western"), 3);
  assert.equal(ringOf(web, "music"), undefined);
});

test("one loved title isn't enough to be close, but two are a start", () => {
  const words = [word("genre:War"), word("genre:Western")];
  const web = buildWeb([title("loved", "War"), ...many(2, "loved", "Western")], words);
  assert.equal(ringOf(web, "war"), 3);
  assert.equal(ringOf(web, "western"), 1);
});

test("what you named is liked, even with one title, and even off the list", () => {
  const web = buildWeb([title("liked", "", "", ["kw:chess"])], [word("kw:chess")]);
  assert.deepEqual(web.themes.map((t) => [t.label, t.ring, t.said]), [["chess", 1, true]]);
});

test("a reason stops counting once the title is rated down", () => {
  assert.deepEqual(buildWeb([title("meh", "", "", ["kw:chess"])], []).themes, []);
});

test("a genre you turned down stays away, whatever you rated", () => {
  const web = buildWeb(many(6, "loved", "Animation"), [word("genre:Animation")], ["Animation"]);
  assert.deepEqual(web.themes.map((t) => [t.ring, t.turned_down]), [[2, true]]);
});

test("passing on a genre more often than you liked it moves it to less interested", () => {
  const words = [word("genre:Romance"), word("kw:romcom"), word("genre:Western")];
  const pass = { genres: "Romance", keywords: "" };
  assert.equal(ringOf(buildWeb([], words, [], [pass]), "romance"), 3);
  const web = buildWeb([title("liked", "Romance")], words, [], [pass, pass]);
  assert.deepEqual(web.themes.map((t) => [t.label, t.ring, t.passes]), [["romance", 2, 2], ["western", 3, 0]]);
  // Ten you liked outweigh a few you passed on.
  assert.equal(ringOf(buildWeb(many(10, "loved", "Romance"), words, [], [pass, pass]), "romance"), 0);
});

test("starters are the best rated ones you haven't seen, saved or turned down", async () => {
  const db = fakeD1();
  const add = (sql) => db.sqlite.prepare(sql).run();
  [["Seen", 99], ["Cartoon", 98], ["Best", 97], ["Passed", 96], ["Saved", 95], ["Good", 90], ["Fine", 80], ["Poor", 20], ["Unscored", null]].forEach(([name, score], n) => {
    add(`INSERT INTO catalog (kind, tmdb_id, title, rt_score, rt_audience_score) VALUES ('movie', ${n}, '${name}', ${score}, ${score})`);
    add(`INSERT INTO title_details (kind, tmdb_id, genres, keywords, fetched_at) VALUES ('movie', ${n}, '${name === "Cartoon" ? "Animation, " : ""}Western', '', 'now')`);
    add(`INSERT INTO availability VALUES ('movie', ${n}, 'Netflix')`);
  });
  add("INSERT INTO ratings VALUES ('me', 'movie', 0, 'liked', 'now'), ('me', 'movie', 2, 'not_seen', 'now')");
  add("INSERT INTO genre_dislikes VALUES ('me', 'Animation', 'now')");
  add("INSERT INTO dismissals VALUES ('me', 'movie', 3, 'not_interested', NULL, 'now')");
  add("INSERT INTO watchlist VALUES ('me', 'movie', 4, 'now')");
  const { titles } = await starters(db, "genre:Western");
  assert.deepEqual(titles.map((t) => t.title), ["Best", "Good", "Fine"]);
  assert.match(titles[0].rt_scores, /critics 97%, RT audience 97%/);
  await assert.rejects(starters(db, "kw:nope"), /Which theme/);
});

test("words that say nothing about taste never show", () => {
  assert.deepEqual(buildWeb(many(5, "loved", "Drama", "california"), [word("kw:california"), word("genre:Drama")]).themes, []);
});

test("a keyword with a genre's name counts as the genre", () => {
  const web = buildWeb([...many(2, "loved", "Horror"), ...many(3, "loved", "Drama", "horror")], [word("genre:Horror")]);
  assert.deepEqual(web.themes.map((t) => [t.feature, t.titles.length]), [["genre:Horror", 5]]);
});

test("two names for the same titles make one circle", () => {
  const web = buildWeb(many(5, "loved", "Documentary", "sports documentary"), [word("genre:Documentary", 44), word("kw:sports documentary", 3)]);
  assert.deepEqual(web.themes.map((t) => t.label), ["sports documentary"]);
});

test("when the closest ring is full, the rest move out one ring", () => {
  const rated = [...many(9, "loved", "War"), ...many(5, "loved", "Western")];
  const web = buildWeb(rated, [word("genre:War"), word("genre:Western")], [], [], [1, 5, 5, 5]);
  assert.deepEqual([ringOf(web, "war"), ringOf(web, "western")], [0, 1]);
});

test("a far theme joins what it's found with on your services", () => {
  const themes = [{ feature: "genre:Comedy", ring: 1, available: 30 }, { feature: "genre:War", ring: 0, available: 30 },
    { feature: "genre:Romance", ring: 3, available: 30 }];
  const rows = [{ genres: "Comedy, Romance" }, { genres: "Comedy, Romance" }, { genres: "War, Romance" }];
  assert.deepEqual(farLinks(themes, rows).map(({ a, b, shared, yours }) => [a, b, shared, yours]), [[2, 0, 2, false]]);
});

test("the web is read from the database, far links included", async () => {
  const db = fakeD1();
  const add = (sql) => db.sqlite.prepare(sql).run();
  assert.deepEqual(await tasteWeb(db), { themes: [], titles: [], links: [] });
  for (let n = 1; n <= 12; n++) {
    add(`INSERT INTO titles (kind, tmdb_id, title) VALUES ('tv', ${n}, 'Show ${n}')`);
    add(`INSERT INTO catalog (kind, tmdb_id, title) VALUES ('tv', ${n}, 'Show ${n}')`);
    add(`INSERT INTO title_details (kind, tmdb_id, genres, keywords, fetched_at) VALUES ('tv', ${n}, '${n > 6 ? "Comedy, Romance" : "Comedy"}', 'Sitcom', 'now')`);
  }
  add("INSERT INTO ratings VALUES ('me', 'tv', 1, 'loved', '1'), ('me', 'tv', 2, 'liked', '2'), ('me', 'tv', 3, 'loved', '3'), ('me', 'tv', 4, 'not_seen', '4')");
  add("INSERT INTO rating_reasons VALUES ('me', 'tv', 1, 'kw:chess', 'now')");
  add("INSERT INTO genre_dislikes (viewer, genre, created_at) VALUES ('me', 'Western', 'now')");
  add("INSERT INTO taste_words VALUES ('genre:Comedy', 'comedy', 12), ('genre:Romance', 'romance', 12)");
  const web = await tasteWeb(db);
  assert.deepEqual(web.themes.map((t) => [t.label, t.ring]), [["sitcom", 1], ["chess", 1], ["western", 2], ["romance", 3]]);
  assert.deepEqual(web.titles.map((t) => t.title), ["Show 3", "Show 1", "Show 2"]);
  const named = web.links.map((l) => [web.themes[l.a].label, web.themes[l.b].label, l.shared, l.yours]);
  assert.deepEqual(named, [["sitcom", "chess", 1, true], ["romance", "sitcom", 6, false]]);
});

test("every circle sits on its ring, and a full web has no names on top of each other", () => {
  const themes = [7, 8, 4, 6].flatMap((count, ring) => Array.from({ length: count }, (_, n) => (
    { ring, size: 6 + n % 4, lines: n % 3 ? ["adventure"] : ["organized", "crime"] })));
  const links = themes.slice(1).map((_, i) => ({ a: i, b: i + 1, strength: 0.4 }));
  const spots = placeThemes(themes, links);
  spots.forEach((spot, i) => {
    const ring = RINGS[themes[i].ring];
    assert.ok(Math.abs(((spot.x - WEB.x) / ring.rx) ** 2 + ((spot.y - WEB.y) / ring.ry) ** 2 - 1) < 1e-9);
    assert.ok(spot.left >= 0 && spot.right <= WEB.width);
    spots.forEach((other, j) => { if (j > i) assert.equal(overlapArea(spot, other), 0, `${i} and ${j}`); });
  });
  assert.deepEqual(placeThemes(themes, links), spots);
});

test("long names split near the middle", () => {
  assert.deepEqual(twoLines("war"), ["war"]);
  assert.deepEqual(twoLines("sports documentary"), ["sports", "documentary"]);
  assert.deepEqual(twoLines("documentaries"), ["documentaries"]);
});

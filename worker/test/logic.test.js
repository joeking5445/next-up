// Tests for the website's logic. Run with: node --test worker/test/*.test.js

import { test } from "node:test";
import assert from "node:assert/strict";
import { isAuthorized, parseCookies, pickList, safeEqual, sessionToken, validateRatings } from "../src/logic.js";

const GOOD = { kind: "tv", tmdb_id: 1396, title: "Breaking Bad", year: "2008", poster_url: null, rating: "loved" };

test("a good rating passes and extra fields are dropped", () => {
  const [item] = validateRatings({ ratings: [{ ...GOOD, sneaky: "value" }] });
  assert.equal(item.title, "Breaking Bad");
  assert.equal("sneaky" in item, false);
});

test("not seen is allowed", () => {
  assert.equal(validateRatings({ ratings: [{ ...GOOD, rating: "not_seen" }] })[0].rating, "not_seen");
});

test("bad ratings are refused", () => {
  assert.throws(() => validateRatings({ ratings: [{ ...GOOD, rating: "amazing" }] }), /Unknown rating/);
  assert.throws(() => validateRatings({ ratings: [{ ...GOOD, tmdb_id: "1396" }] }), /needs a kind/);
  assert.throws(() => validateRatings({ ratings: [{ ...GOOD, kind: "game" }] }), /needs a kind/);
  assert.throws(() => validateRatings({ ratings: [{ ...GOOD, title: "" }] }), /needs a kind/);
  assert.throws(() => validateRatings({ ratings: "loved" }), /list called/);
  assert.throws(() => validateRatings(null), /list called/);
});

test("session token is the same for the same password and differs otherwise", async () => {
  assert.equal(await sessionToken("pass"), await sessionToken("pass"));
  assert.notEqual(await sessionToken("pass"), await sessionToken("other"));
});

test("cookies are read", () => {
  assert.deepEqual(parseCookies("a=1; next_up_session=abc"), { a: "1", next_up_session: "abc" });
  assert.deepEqual(parseCookies(null), {});
});

test("safeEqual", () => {
  assert.equal(safeEqual("secret", "secret"), true);
  assert.equal(safeEqual("secret", "secreT"), false);
  assert.equal(safeEqual("secret", "secret2"), false);
});

test("signed in with the cookie or the password header, not otherwise", async () => {
  const token = await sessionToken("pass");
  const request = (headers) => new Request("https://example.com/", { headers });
  assert.equal(await isAuthorized(request({ Cookie: `next_up_session=${token}` }), "pass"), true);
  assert.equal(await isAuthorized(request({ "X-Next-Up-Password": "pass" }), "pass"), true);
  assert.equal(await isAuthorized(request({ Cookie: "next_up_session=wrong" }), "pass"), false);
  assert.equal(await isAuthorized(request({ "X-Next-Up-Password": "nope" }), "pass"), false);
  assert.equal(await isAuthorized(request({}), "pass"), false);
});

test("pick lists", () => {
  assert.equal(pickList("tv"), "tv");
  assert.equal(pickList("movie"), "movie");
  assert.equal(pickList(null), "all");
  assert.equal(pickList("drop table"), "all");
});

test("dismissals: not interested is for good, not tonight is a week", async () => {
  const { validateDismissal } = await import("../src/logic.js");
  const now = new Date("2026-12-16T12:00:00Z");
  const base = { kind: "movie", tmdb_id: 268, title: "Batman" };
  assert.equal(validateDismissal({ ...base, reason: "not_interested" }, now).hidden_until, null);
  assert.equal(validateDismissal({ ...base, reason: "not_tonight" }, now).hidden_until, "2026-12-23T12:00:00.000Z");
  assert.throws(() => validateDismissal({ ...base, reason: "too_old" }, now), /Unknown reason/);
  assert.throws(() => validateDismissal({ reason: "not_tonight" }, now), /needs a kind/);
});

test("validateTitle keeps only title fields", async () => {
  const { validateTitle } = await import("../src/logic.js");
  assert.deepEqual(validateTitle({ kind: "tv", tmdb_id: 1, title: "X", rating: "loved", extra: 1 }),
    { kind: "tv", tmdb_id: 1, title: "X", year: null, poster_url: null });
});

test("not my genre needs genres, and genres are checked", async () => {
  const { validateDismissal } = await import("../src/logic.js");
  const base = { kind: "tv", tmdb_id: 1, title: "X" };
  assert.deepEqual(validateDismissal({ ...base, reason: "not_my_genre", genres: ["Animation"] }).genres, ["Animation"]);
  assert.equal(validateDismissal({ ...base, reason: "not_my_genre", genres: ["Animation"] }).hidden_until, null);
  assert.throws(() => validateDismissal({ ...base, reason: "not_my_genre" }), /at least one genre/);
  assert.throws(() => validateDismissal({ ...base, reason: "not_my_genre", genres: [42] }), /short list/);
  assert.deepEqual(validateDismissal({ ...base, reason: "not_tonight" }).genres, []);
});

test("trailer and IMDb links", async () => {
  const { withLinks } = await import("../src/logic.js");
  const row = withLinks({ trailer_key: "abc", imdb_id: "tt0903747" });
  assert.equal(row.trailer_url, "https://www.youtube.com/watch?v=abc");
  assert.equal(row.imdb_url, "https://www.imdb.com/title/tt0903747/");
  assert.equal(withLinks({}).trailer_url, null);
});

test("quick filters read their own list and can narrow by kind", async () => {
  const { pickQuery } = await import("../src/logic.js");
  assert.deepEqual(pickQuery(null, "music"), { list: "filter:music", kind: null });
  assert.deepEqual(pickQuery("tv", "feel_good"), { list: "filter:feel_good", kind: "tv" });
  assert.deepEqual(pickQuery("movie", null), { list: "movie", kind: null });
  assert.deepEqual(pickQuery(null, "drop table;"), { list: "all", kind: null });
});

// Tests for the Back button after a rating.

import { test } from "node:test";
import assert from "node:assert/strict";
import { beforeRating, undoRating } from "../src/data.js";
import { validateRatingUndo } from "../src/logic.js";
import { fakeD1 } from "./d1.js";

const show = { kind: "tv", tmdb_id: 1, title: "Show 1" };
const undo = (db, before) => undoRating(db, validateRatingUndo({ ...show, before }));
const rate = (db, rating) => db.sqlite.prepare("INSERT OR REPLACE INTO ratings VALUES ('me', 'tv', 1, ?, 'now')").run(rating);

test("back removes a first rating and restores the title's place on My list", async () => {
  const db = fakeD1();
  const added = "2026-12-20T10:00:00.000Z";
  db.sqlite.prepare("INSERT INTO watchlist VALUES ('me', 'tv', 1, ?)").run(added);
  const before = await beforeRating(db, show);
  assert.deepEqual(before, { rating: null, list_added_at: added });
  rate(db, "loved");
  db.sqlite.exec("DELETE FROM watchlist");
  await undo(db, before);
  assert.deepEqual(await beforeRating(db, show), before);
});

test("back restores an earlier answer instead of deleting it", async () => {
  const db = fakeD1();
  rate(db, "not_seen");
  const before = await beforeRating(db, show);
  rate(db, "liked");
  await undo(db, before);
  assert.deepEqual(await beforeRating(db, show), { rating: "not_seen", list_added_at: null });
});

test("undo requests are checked", () => {
  assert.throws(() => validateRatingUndo({ ...show, before: { rating: "amazing" } }), /Unknown rating/);
  assert.throws(() => validateRatingUndo({ ...show, before: { list_added_at: "soon" } }), /date/);
  assert.throws(() => validateRatingUndo({ before: {} }), /needs a kind/);
});

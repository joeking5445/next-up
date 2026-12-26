// Tests for taking back a "Not for me" tap.

import { test } from "node:test";
import assert from "node:assert/strict";
import { dismissTitle, profile, undoDismissal } from "../src/data.js";
import { validateDismissal, validateUndo } from "../src/logic.js";
import { fakeD1 } from "./d1.js";

const show = (id) => ({ kind: "tv", tmdb_id: id, title: `Show ${id}` });
const wrongGenre = (id, genres) => validateDismissal({ ...show(id), reason: "not_my_genre", genres });

test("undo brings the title back but keeps genres turned down earlier", async () => {
  const db = fakeD1();
  await dismissTitle(db, wrongGenre(1, ["Family"]));
  const added = await dismissTitle(db, wrongGenre(2, ["Animation", "Family"]));
  assert.deepEqual(added, ["Animation"]);
  await undoDismissal(db, validateUndo({ ...show(2), genres: added }));
  assert.deepEqual((await profile(db)).disliked_genres, ["Family"]);
  const { results } = await db.prepare("SELECT tmdb_id FROM dismissals").all();
  assert.deepEqual(results, [{ tmdb_id: 1 }]);
});

test("undo requests are checked", () => {
  assert.deepEqual(validateUndo(show(1)).genres, []);
  assert.throws(() => validateUndo({}), /needs a kind/);
  assert.throws(() => validateUndo({ ...show(1), genres: "Animation" }), /short list/);
});

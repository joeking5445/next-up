"""Tests for choosing the tap grid. Uses a fake TMDB, so no internet."""

import unittest

from next_up import db
from next_up.candidates import build_grid, mix
from next_up.seeds import SEED_TITLES
from tests.fakes import FakeTmdb, show


class MixTest(unittest.TestCase):
    def test_takes_turns_between_lists(self):
        a = [show(1), show(2), show(3)]
        b = [show(10), show(11)]
        self.assertEqual([t["tmdb_id"] for t in mix([a, b], set(), 10)], [1, 10, 2, 11, 3])

    def test_drops_repeats(self):
        a = [show(1), show(2)]
        b = [show(1), show(3)]
        self.assertEqual([t["tmdb_id"] for t in mix([a, b], set(), 10)], [1, 2, 3])

    def test_skips_already_rated(self):
        self.assertEqual([t["tmdb_id"] for t in mix([[show(1), show(2)]], {("tv", 1)}, 10)], [2])

    def test_stops_at_size(self):
        self.assertEqual(len(mix([[show(n) for n in range(50)]], set(), 24)), 24)

    def test_same_id_different_kind_is_not_a_repeat(self):
        grid = mix([[show(5, kind="tv"), show(5, kind="movie")]], set(), 10)
        self.assertEqual(len(grid), 2)

    def test_no_lists(self):
        self.assertEqual(mix([], set(), 10), [])


class BuildGridTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        first_seed = SEED_TITLES[0]["title"]
        self.client = FakeTmdb({first_seed: [show(1), show(2), show(3)]})

    def test_seeds_are_saved_as_ratings(self):
        build_grid(self.conn, self.client)
        loved = [s for s in SEED_TITLES if s["rating"] == "loved"]
        self.assertEqual(db.rating_counts(self.conn)["loved"], len(loved))

    def test_grid_comes_from_recommendations(self):
        grid = build_grid(self.conn, self.client)
        self.assertEqual([t["tmdb_id"] for t in grid], [1, 2, 3])

    def test_rated_titles_do_not_come_back(self):
        db.save_rating(self.conn, show(2), db.NOT_SEEN)
        grid = build_grid(self.conn, self.client)
        self.assertEqual([t["tmdb_id"] for t in grid], [1, 3])

    def test_a_changed_seed_rating_is_kept(self):
        build_grid(self.conn, self.client)
        seed = self.client.find(SEED_TITLES[0]["title"], "tv")
        db.save_rating(self.conn, seed, "bailed")
        build_grid(self.conn, self.client)
        self.assertEqual(db.rating_counts(self.conn)["bailed"], 1)


if __name__ == "__main__":
    unittest.main()

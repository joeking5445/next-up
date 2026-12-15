"""Tests for choosing the tap grid. Uses a fake TMDB, so no internet."""

import random
import unittest

from next_up import db
from next_up.candidates import build_grid, choose_drivers, mix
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


def taste(n_loved, n_liked):
    loved = [{**show(n), "rating": "loved"} for n in range(n_loved)]
    liked = [{**show(100 + n), "rating": "liked"} for n in range(n_liked)]
    return loved + liked


class ChooseDriversTest(unittest.TestCase):
    def test_everything_when_under_the_limit(self):
        self.assertEqual(len(choose_drivers(taste(3, 2), 12)), 5)

    def test_never_more_than_the_limit(self):
        self.assertEqual(len(choose_drivers(taste(20, 20), 12)), 12)

    def test_loved_titles_come_before_liked(self):
        drivers = choose_drivers(taste(15, 10), 12)
        self.assertTrue(all(d["rating"] == "loved" for d in drivers))

    def test_liked_titles_fill_the_rest(self):
        drivers = choose_drivers(taste(3, 20), 12)
        self.assertEqual([d["rating"] for d in drivers].count("loved"), 3)
        self.assertEqual(len(drivers), 12)

    def test_every_loved_title_gets_a_turn(self):
        rng = random.Random(1)
        picked = set()
        for _ in range(50):
            picked |= {d["tmdb_id"] for d in choose_drivers(taste(20, 0), 12, rng)}
        self.assertEqual(picked, set(range(20)))


class BuildGridTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        # Every seed gets the same recommendations, so the test doesn't
        # depend on which seeds are picked to steer the round.
        self.client = FakeTmdb({s["title"]: [show(1), show(2), show(3)] for s in SEED_TITLES})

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

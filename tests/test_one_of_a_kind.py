"""Tests for One of a kind: finding the right title, checking your services,
and ranking what's there. No internet."""

import unittest
import urllib.error

from next_up import db
from next_up.filters import ONE_OF_A_KIND
from next_up.one_of_a_kind import STYLES, TITLES, best_match, refresh, services_of
from next_up.picks import build_picks
from next_up.tmdb import parse_providers
from tests.fakes import FakeTmdb


def result(tmdb_id, name, year, kind="tv"):
    return {"kind": kind, "tmdb_id": tmdb_id, "title": name, "year": str(year), "poster_url": None}


LIST = [("experiment", "tv", "The Rehearsal", 2022, "Practice for real life."),
        ("knows", "tv", "Interior Chinatown", 2024, "A background character wakes up.")]


class ListTest(unittest.TestCase):
    def test_every_line_is_filled_in(self):
        for style, kind, name, year, why in TITLES:
            self.assertIn(style, STYLES, name)
            self.assertIn(kind, ("tv", "movie"), name)
            self.assertIsInstance(year, int, name)
            self.assertTrue(why.endswith("."), name)
            self.assertLessEqual(len(why), 130, name)
        self.assertEqual(len({(t[1], t[2]) for t in TITLES}), len(TITLES))


class MatchTest(unittest.TestCase):
    def test_name_and_year_must_fit(self):
        found = [result(1, "Flow", 1999), result(2, "Flow State", 2024), result(3, "FLOW.", 2025)]
        self.assertEqual(best_match(found, "Flow", 2024)["tmdb_id"], 3)
        self.assertIsNone(best_match(found, "Flow", 2012))

    def test_plans_with_ads_count_and_buying_does_not(self):
        payload = {"results": {"US": {"flatrate": [{"provider_id": 1899}], "ads": [{"provider_id": 2100}],
                                      "buy": [{"provider_id": 8}]}, "GB": {"flatrate": [{"provider_id": 350}]}}}
        self.assertEqual(services_of(parse_providers(payload, "US")), ["HBO Max", "Prime Video"])
        self.assertEqual(parse_providers({}, "US"), [])


class RefreshTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.tmdb = FakeTmdb()
        self.tmdb.found = {"The Rehearsal": [result(1, "The Rehearsal", 2022)],
                           "Interior Chinatown": [result(2, "Interior Chinatown", 2024)]}
        self.tmdb.provider_ids = {1: [1899], 2: [15]}

    def refresh(self, titles=LIST):
        return refresh(self.conn, self.tmdb, titles, log=lambda *_: None)

    def test_only_titles_on_your_services_are_kept_and_they_get_scored(self):
        self.assertEqual([t["tmdb_id"] for t in self.refresh()], [1])
        self.assertEqual([t["imdb_id"] for t in db.titles_needing_scores(self.conn, 10)], ["tt0000001"])

    def test_a_title_only_watchmode_found_is_kept(self):
        self.tmdb.provider_ids = {}
        db.replace_service_titles(self.conn, "Netflix", [{**result(1, "The Rehearsal", 2022), "watchmode_id": 5, "imdb_id": "tt5"}])
        self.assertEqual([t["tmdb_id"] for t in self.refresh()], [1])

    def test_one_failed_lookup_does_not_stop_the_rest(self):
        good = self.tmdb.search

        def search(title, kind, year):
            if title == "Interior Chinatown":
                raise urllib.error.URLError("down")
            return good(title, kind, year)
        self.tmdb.search = search
        self.assertEqual(len(self.refresh(LIST[::-1])), 1)

    def test_picks_say_why_keep_my_list_and_drop_rated(self):
        self.tmdb.provider_ids = {1: [1899], 2: [8]}
        self.refresh()
        for n in (1, 2):
            db.save_scores(self.conn, "tv", n, {"imdb": 80, "rotten_tomatoes": 90})
        db.add_to_watchlist(self.conn, result(1, "The Rehearsal", 2022))
        picks = build_picks(self.conn, self.tmdb, count=None, filter_key=ONE_OF_A_KIND)
        self.assertEqual({p["tmdb_id"]: (p["style"], p["saved"]) for p in picks},
                         {1: ("Real life as an experiment", True), 2: ("Knows it's a story", False)})
        db.save_rating(self.conn, result(2, "Interior Chinatown", 2024), "loved")
        picks = build_picks(self.conn, self.tmdb, count=None, filter_key=ONE_OF_A_KIND)
        self.assertEqual([p["tmdb_id"] for p in picks], [1])


if __name__ == "__main__":
    unittest.main()

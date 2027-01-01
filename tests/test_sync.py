"""Tests for the catalog sync, with fake Watchmode and OMDb. No internet."""

import io
import unittest
import urllib.error
from unittest import mock

from next_up import db
from next_up.sync import OmdbLimitReached, omdb_scores, run_sync
from tests.fakes import FakeWatchmode, wm_title

SERVICES = {"Netflix": 203, "Prime Video": 26}


def quiet(*_):
    pass


def scores_for(imdb_id):
    return {"imdb": 80, "rotten_tomatoes": 90, "metacritic": None}


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        self.watchmode = FakeWatchmode(
            titles_by_service={203: [wm_title(1), wm_title(2)], 26: [wm_title(2), wm_title(3, kind="movie")]},
            releases=[{"title": "New Show", "source_id": 203, "tmdb_type": "tv", "tmdb_id": 9,
                       "season_number": 1, "source_release_date": "2026-12-20"}],
            leaving=[{"title": "Old Movie", "provider_id": 26, "leaving_date": "2026-12-31", "season": None}],
        )

    def sync(self, lookup=scores_for, **overrides):
        options = {"services": SERVICES, "region": "US", "titles_per_service": 100, "max_lookups": 100, "log": quiet}
        options.update(overrides)
        return run_sync(self.conn, self.watchmode, lookup, **options)

    def availability(self):
        return sorted(tuple(row) for row in self.conn.execute("SELECT tmdb_id, service FROM availability"))

    def test_saves_which_service_has_each_title(self):
        self.sync()
        self.assertEqual(self.availability(), [(1, "Netflix"), (2, "Netflix"), (2, "Prime Video"), (3, "Prime Video")])

    def test_uses_one_watchmode_request_per_service_plus_two(self):
        self.assertEqual(self.sync()["watchmode_requests"], len(SERVICES) + 2)

    def test_scores_are_saved_as_numbers(self):
        self.sync()
        row = self.conn.execute("SELECT imdb_score, rt_score, metacritic_score FROM catalog WHERE tmdb_id = 1").fetchone()
        self.assertEqual(tuple(row), (80, 90, None))

    def test_scored_titles_are_not_looked_up_again(self):
        self.assertEqual(self.sync()["scored"], 3)
        self.assertEqual(self.sync()["scored"], 0)

    def test_score_lookups_are_capped(self):
        self.assertEqual(self.sync(max_lookups=2)["scored"], 2)
        self.assertEqual(self.sync(max_lookups=2)["scored"], 1)

    def test_stops_scoring_at_omdb_limit(self):
        calls = []

        def limited(imdb_id):
            calls.append(imdb_id)
            if len(calls) == 2:
                raise OmdbLimitReached()
            return scores_for(imdb_id)

        self.assertEqual(self.sync(lookup=limited)["scored"], 1)
        self.assertEqual(len(calls), 2)

    def test_titles_without_imdb_id_are_not_scored(self):
        self.watchmode.titles_by_service = {203: [wm_title(7, imdb=False)]}
        self.assertEqual(self.sync()["scored"], 0)

    def test_a_title_that_left_a_service_is_dropped(self):
        self.sync()
        self.watchmode.titles_by_service[203] = [wm_title(1)]
        self.sync()
        self.assertNotIn((2, "Netflix"), self.availability())
        self.assertIn((2, "Prime Video"), self.availability())

    def test_a_removed_service_is_forgotten(self):
        self.sync()
        self.sync(services={"Netflix": 203})
        self.assertTrue(all(service == "Netflix" for _, service in self.availability()))

    def test_new_and_leaving_are_saved(self):
        result = self.sync()
        self.assertEqual([a["title"] for a in result["arrivals"]], ["New Show"])
        self.assertEqual(tuple(self.conn.execute("SELECT title, service FROM departures").fetchone()), ("Old Movie", "Prime Video"))

    def test_a_recheck_finds_new_awards_and_keeps_what_was_there(self):
        self.sync()
        self.conn.execute("UPDATE catalog SET rt_score = 95, awards_checked_at = '2020-01-01' WHERE tmdb_id = 1")
        self.assertEqual(self.sync(lookup=lambda _: {"rotten_tomatoes": 91, "awards": "Won 2 Oscars. 9 wins total"})["scored"], 1)
        row = self.conn.execute("SELECT imdb_score, rt_score, awards FROM catalog WHERE tmdb_id = 1").fetchone()
        self.assertEqual(tuple(row), (80, 95, "Won 2 Oscars. 9 wins total"))

    def test_titles_scored_before_awards_existed_are_checked_picks_first(self):
        self.sync()
        self.conn.execute("UPDATE catalog SET awards_checked_at = NULL")
        self.conn.execute("""INSERT INTO picks (list, position, kind, tmdb_id, title, services, reason, scores, score)
                             VALUES ('all', 0, 'movie', 3, 'Title 3', '', '', '', 1)""")
        due = db.titles_needing_scores(self.conn, 10)
        self.assertEqual([t["tmdb_id"] for t in due], [3, 1, 2])

    def test_sync_is_recorded(self):
        self.sync()
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM sync_runs").fetchone()[0], 1)


class OmdbLimitTest(unittest.TestCase):
    def refused(self, body):
        error = urllib.error.HTTPError("https://x", 401, "Unauthorized", {}, io.BytesIO(body))
        return mock.patch("next_up.sync.fetch_by_imdb_id", side_effect=error)

    def test_a_limit_sent_as_401_is_a_limit_but_a_bad_key_is_not(self):
        with self.refused(b'{"Error": "Request limit reached!"}'), self.assertRaises(OmdbLimitReached):
            omdb_scores("tt1", "key")
        with self.refused(b'{"Error": "Invalid API key!"}'), self.assertRaises(urllib.error.HTTPError):
            omdb_scores("tt1", "key")


if __name__ == "__main__":
    unittest.main()

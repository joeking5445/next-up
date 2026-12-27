"""Tests for both Rotten Tomatoes scores. No internet or key needed."""

import io
import json
import unittest
import urllib.error
from unittest import mock

from next_up import cloud, db
from next_up.mdblist import MdblistClient, MdblistStopped, MdblistUnavailable, parse_rt_scores
from next_up.sync import look_up_rt_scores
from tests.fakes import FakeD1, show


def quiet(*_):
    pass


def answer(*ratings):
    return {"ratings": [{"source": source, "score": score} for source, score in ratings]}


class ParseTest(unittest.TestCase):
    def test_both_scores(self):
        self.assertEqual(parse_rt_scores(answer(("imdb", 81), ("tomatoes", 97), ("popcorn", 90))),
                         {"critics": 97, "audience": 90})

    def test_every_name_for_the_audience_score(self):
        for name in ("popcorn", "tomatoesaudience", "audience"):
            self.assertEqual(parse_rt_scores(answer((name, 78)))["audience"], 78, name)

    def test_missing_empty_and_zero_scores_stay_empty(self):
        nothing = {"critics": None, "audience": None}
        for record in ({}, {"ratings": None}, answer(("tomatoes", None), ("popcorn", 0)), answer(("tomatoes", 970))):
            self.assertEqual(parse_rt_scores(record), nothing)


class ClientTest(unittest.TestCase):
    def ask(self, result, kind="tv"):
        with mock.patch("urllib.request.urlopen", side_effect=[result]) as opened:
            scores = MdblistClient("secret-key", pause=0).rt_scores(kind, 5)
        self.url = opened.call_args.args[0].full_url
        return scores

    def reply(self, body):
        return io.BytesIO(json.dumps(body).encode())

    def refusal(self, code):
        return urllib.error.HTTPError("https://x/?apikey=secret-key", code, "No", {}, io.BytesIO(b""))

    def test_asks_for_a_show_by_tmdb_id(self):
        self.assertEqual(self.ask(self.reply(answer(("tomatoes", 97))))["critics"], 97)
        self.assertIn("/tmdb/show/5?", self.url)

    def test_unknown_title_has_no_scores(self):
        self.assertEqual(self.ask(self.refusal(404)), {"critics": None, "audience": None})

    def test_limit_or_bad_key_stops_without_showing_the_key(self):
        for result in (self.refusal(429), self.refusal(401), self.reply({"error": "API Limit Reached!"})):
            with self.assertRaises(MdblistStopped) as caught:
                self.ask(result)
            self.assertNotIn("secret-key", str(caught.exception))

    def test_an_outage_is_only_about_one_title(self):
        for result in (self.refusal(500), urllib.error.URLError("down"), TimeoutError(), self.reply(["odd"])):
            with self.assertRaises(MdblistUnavailable):
                self.ask(result)


class LookUpTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        titles = [{**show(n), "watchmode_id": n, "imdb_id": None} for n in (1, 2, 3)]
        db.replace_service_titles(self.conn, "Netflix", titles)

    def row(self, tmdb_id):
        return tuple(self.conn.execute(
            "SELECT rt_score, rt_audience_score FROM catalog WHERE tmdb_id = ?", (tmdb_id,)).fetchone())

    def run_with(self, lookup, limit=100):
        return look_up_rt_scores(self.conn, lookup, limit, log=quiet)

    def test_saves_both_and_keeps_the_critic_score_omdb_found(self):
        db.save_scores(self.conn, "tv", 1, {"rotten_tomatoes": 88})
        found = {1: {"critics": None, "audience": 70}, 2: {"critics": 63, "audience": 81}}
        self.run_with(lambda kind, n: found.get(n, {"critics": None, "audience": None}))
        self.assertEqual([self.row(n) for n in (1, 2, 3)], [(88, 70), (63, 81), (None, None)])

    def test_a_checked_title_waits_before_it_is_checked_again(self):
        nothing = lambda kind, n: {"critics": None, "audience": None}
        self.assertEqual(self.run_with(nothing), 3)
        self.assertEqual(self.run_with(nothing), 0)
        self.conn.execute("UPDATE catalog SET rt_checked_at = '2020-01-01' WHERE tmdb_id = 2")
        self.assertEqual(self.run_with(nothing), 1)

    def test_titles_in_your_picks_go_first(self):
        db.save_pick_list(self.conn, "all", [show(3)])
        asked = []
        self.run_with(lambda kind, n: asked.append(n) or {"critics": None, "audience": None}, limit=1)
        self.assertEqual(asked, [3])

    def test_a_saved_title_is_checked_even_after_it_leaves_your_services(self):
        db.add_to_watchlist(self.conn, show(2))
        self.conn.execute("DELETE FROM availability")
        self.assertEqual([t["tmdb_id"] for t in db.titles_needing_rt(self.conn, 9, 14)], [2])

    def test_one_failure_is_skipped_but_a_limit_stops(self):
        def lookup(kind, n):
            if n == 1:
                raise MdblistUnavailable("error 500")
            if n == 3:
                raise MdblistStopped("limit")
            return {"critics": 50, "audience": 60}

        self.assertEqual(self.run_with(lookup), 1)
        self.assertEqual({t["tmdb_id"] for t in db.titles_needing_rt(self.conn, 9, 14)}, {1, 3})


class ExistingDatabaseTest(unittest.TestCase):
    def test_an_older_online_database_gets_the_new_columns(self):
        d1 = FakeD1()
        d1.query("CREATE TABLE catalog (kind TEXT, tmdb_id INTEGER, rt_score INTEGER, PRIMARY KEY (kind, tmdb_id))")
        d1.query("INSERT INTO catalog VALUES ('tv', 1, 90)")
        cloud.ensure_schema(d1)
        cloud.ensure_schema(d1)  # running it again is harmless
        self.assertEqual(d1.query("SELECT rt_score, rt_audience_score, rt_checked_at FROM catalog"),
                         [{"rt_score": 90, "rt_audience_score": None, "rt_checked_at": None}])


if __name__ == "__main__":
    unittest.main()

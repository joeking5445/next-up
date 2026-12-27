"""Tests for dismissing picks and My list. In-memory database, no internet."""

import json
import unittest
from datetime import datetime, timedelta, timezone

from next_up import cloud, db
from next_up.app import parse_dismissal
from next_up.picks import build_picks
from tests.fakes import FakeD1, FakeTmdb, show


class DismissTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")

    def test_not_interested_hides_for_good(self):
        db.dismiss(self.conn, show(1), "not_interested")
        self.assertIn(("tv", 1), db.hidden_keys(self.conn))
        self.assertIsNone(self.conn.execute("SELECT hidden_until FROM dismissals").fetchone()[0])

    def test_not_tonight_hides_for_a_week(self):
        db.dismiss(self.conn, show(1), "not_tonight")
        until = datetime.fromisoformat(self.conn.execute("SELECT hidden_until FROM dismissals").fetchone()[0])
        self.assertAlmostEqual((until - datetime.now(timezone.utc)).days, 6, delta=1)
        self.assertIn(("tv", 1), db.hidden_keys(self.conn))

    def test_after_a_week_it_can_come_back(self):
        db.dismiss(self.conn, show(1), "not_tonight")
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        self.conn.execute("UPDATE dismissals SET hidden_until = ?", (past,))
        self.assertNotIn(("tv", 1), db.hidden_keys(self.conn))

    def test_unknown_reason_is_refused(self):
        with self.assertRaises(ValueError):
            db.dismiss(self.conn, show(1), "too_old")

    def test_page_request_is_checked(self):
        title, reason, _ = parse_dismissal(json.dumps({**show(1), "reason": "not_tonight", "extra": 1}).encode())
        self.assertEqual((title["tmdb_id"], reason), (1, "not_tonight"))
        self.assertNotIn("extra", title)
        with self.assertRaises(ValueError):
            parse_dismissal(json.dumps({**show(1), "reason": "nope"}).encode())


class MyListTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")

    def test_add_and_remove(self):
        db.add_to_watchlist(self.conn, show(1, "Shogun"))
        self.assertEqual([i["title"] for i in db.watchlist_items(self.conn)], ["Shogun"])
        db.remove_from_watchlist(self.conn, "tv", 1)
        self.assertEqual(db.watchlist_items(self.conn), [])

    def test_saved_titles_are_hidden_from_picks(self):
        db.add_to_watchlist(self.conn, show(1))
        self.assertIn(("tv", 1), db.hidden_keys(self.conn))

    def test_watching_it_takes_it_off_the_list(self):
        db.add_to_watchlist(self.conn, show(1))
        db.save_rating(self.conn, show(1), "liked")
        self.assertEqual(db.watchlist_items(self.conn), [])

    def test_not_seen_keeps_it_on_the_list(self):
        db.add_to_watchlist(self.conn, show(1))
        db.save_rating(self.conn, show(1), db.NOT_SEEN)
        self.assertEqual(len(db.watchlist_items(self.conn)), 1)

    def test_list_shows_services_and_leaving_date(self):
        db.replace_service_titles(self.conn, "Netflix", [{**show(1, "Downton Abbey"), "watchmode_id": 1, "imdb_id": "tt1"}])
        db.replace_departures(self.conn, [{"title": "Downton Abbey", "season": None, "service": "Netflix",
                                           "leaving_date": "2026-12-31"}])
        db.add_to_watchlist(self.conn, show(1, "Downton Abbey"))
        [item] = db.watchlist_items(self.conn)
        self.assertEqual((item["services"], item["leaving_date"]), ("Netflix", "2026-12-31"))

    def test_list_has_both_rotten_tomatoes_scores(self):
        db.replace_service_titles(self.conn, "Netflix", [{**show(1), "watchmode_id": 1, "imdb_id": "tt1"}])
        db.save_rt_scores(self.conn, "tv", 1, {"critics": 63, "audience": 78})
        db.add_to_watchlist(self.conn, show(1))
        [item] = db.watchlist_items(self.conn)
        self.assertEqual((item["rt_score"], item["rt_audience_score"]), (63, 78))


class PicksRespectChoicesTest(unittest.TestCase):
    def test_dismissed_and_saved_titles_are_not_picked(self):
        conn = db.connect(":memory:")
        titles = [{**show(n), "watchmode_id": n, "imdb_id": f"tt{n}"} for n in (1, 2, 3)]
        db.replace_service_titles(conn, "Netflix", titles)
        for n in (1, 2, 3):
            db.save_scores(conn, "tv", n, {"rotten_tomatoes": 90})
        db.dismiss(conn, show(1), "not_interested")
        db.add_to_watchlist(conn, show(2))
        self.assertEqual([p["tmdb_id"] for p in build_picks(conn, FakeTmdb())], [3])


class CloudCopyTest(unittest.TestCase):
    def test_website_choices_come_down_but_never_go_up(self):
        d1 = FakeD1()
        cloud.ensure_schema(d1)
        d1.query("INSERT INTO watchlist VALUES ('me', 'tv', 5, '2026-12-16')")
        local = db.connect(":memory:")
        cloud.copy_down(d1, local)
        self.assertEqual(len(local.execute("SELECT * FROM watchlist").fetchall()), 1)
        # Removed on the phone while the job runs: the job must not bring it back.
        d1.query("DELETE FROM watchlist")
        cloud.copy_up(local, d1)
        self.assertEqual(d1.query("SELECT COUNT(*) AS n FROM watchlist")[0]["n"], 0)


if __name__ == "__main__":
    unittest.main()

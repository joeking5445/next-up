"""Tests for the quick filter chips. Fake TMDB and D1, no internet."""

import os
import sqlite3
import tempfile
import unittest

from next_up import cloud, db
from next_up.config import QUICK_FILTERS
from next_up.filters import chips, filter_list, matches, word_in
from next_up.nightly import prepare
from next_up.picks import add_details, build_picks
from next_up.tmdb import parse_details
from tests.fakes import FakeD1, FakeTmdb, show


def title(genres="", keywords=""):
    return {"genres": genres, "keywords": keywords}


class MatchTest(unittest.TestCase):
    def test_genre_match(self):
        self.assertTrue(matches(title("Documentary, History"), QUICK_FILTERS["documentary"]))
        self.assertFalse(matches(title("Drama"), QUICK_FILTERS["documentary"]))

    def test_keyword_match_is_whole_words(self):
        self.assertTrue(word_in("band", "rock band"))
        self.assertFalse(word_in("band", "husband"))
        self.assertTrue(word_in("feel-good", "feel-good"))
        self.assertTrue(matches(title("Documentary", "american football, nfl"), QUICK_FILTERS["sports"]))
        self.assertFalse(matches(title("Drama", "husband and wife"), QUICK_FILTERS["music"]))

    def test_exclude_wins(self):
        rule = QUICK_FILTERS["feel_good"]
        self.assertTrue(matches(title("Comedy"), rule))
        self.assertFalse(matches(title("Comedy, Crime"), rule))
        self.assertTrue(matches(title("Drama", "heartwarming"), rule))

    def test_chips_keep_config_order(self):
        self.assertEqual([c["key"] for c in chips()], ["one_of_a_kind", *QUICK_FILTERS])
        self.assertEqual(filter_list("music"), "filter:music")


class KeywordsTest(unittest.TestCase):
    def test_tv_and_movie_keywords(self):
        tv = parse_details({"id": 1, "name": "X", "keywords": {"results": [{"name": "nfl"}, {"name": "coach"}]}}, "tv")
        movie = parse_details({"id": 2, "title": "Y", "keywords": {"keywords": [{"name": "concert"}]}}, "movie")
        none = parse_details({"id": 3, "name": "Z"}, "tv")
        self.assertEqual((tv["keywords"], movie["keywords"], none["keywords"]), ("nfl, coach", "concert", ""))

    def test_titles_saved_before_keywords_are_looked_up_again(self):
        conn = db.connect(":memory:")
        conn.execute("INSERT INTO title_details (kind, tmdb_id, overview, fetched_at) VALUES ('tv', 1, 'Old', 'x')")
        client = FakeTmdb(keywords={1: "nfl"})
        self.assertEqual(add_details(conn, client, [show(1)])[0]["keywords"], "nfl")
        add_details(conn, client, [show(1)])
        self.assertEqual(client.detail_calls, 1)


class MigrationTest(unittest.TestCase):
    def test_old_database_gets_the_new_column(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "old.db")
            old = sqlite3.connect(path)
            old.execute("CREATE TABLE title_details (kind TEXT, tmdb_id INTEGER, overview TEXT, genres TEXT, "
                        "imdb_id TEXT, trailer_key TEXT, length TEXT, fetched_at TEXT, PRIMARY KEY (kind, tmdb_id))")
            old.commit()
            old.close()
            db.connect(path).close()
            conn = db.connect(path)  # running it twice is harmless
            self.assertIn("keywords", [row[1] for row in conn.execute("PRAGMA table_info(title_details)")])
            conn.close()

    def test_d1_migration_runs_twice_safely(self):
        d1 = FakeD1()
        cloud.ensure_schema(d1)
        cloud.ensure_schema(d1)
        self.assertIn("keywords", [r["name"] for r in d1.query("PRAGMA table_info(title_details)")])


class FilterPicksTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")
        titles = [{**show(n), "watchmode_id": n, "imdb_id": f"tt{n}"} for n in (1, 2, 3)]
        db.replace_service_titles(self.conn, "Netflix", titles)
        for n in (1, 2, 3):
            db.save_scores(self.conn, "tv", n, {"rotten_tomatoes": 90 - n})
        self.client = FakeTmdb(genres={1: "Drama", 2: "Documentary", 3: "Documentary, Music"},
                               keywords={3: "concert, rock band"})

    def test_only_matching_titles(self):
        self.assertEqual([p["tmdb_id"] for p in build_picks(self.conn, self.client, filter_key="documentary")], [2, 3])
        self.assertEqual([p["tmdb_id"] for p in build_picks(self.conn, self.client, filter_key="music")], [3])

    def test_nightly_saves_a_list_per_chip_and_the_chips(self):
        prepare(self.conn, self.client, log=lambda *_: None)
        rows = self.conn.execute("SELECT list, COUNT(*) FROM picks WHERE list LIKE 'filter:%' GROUP BY list")
        counts = dict(rows.fetchall())
        self.assertEqual((counts.get("filter:documentary"), counts.get("filter:music")), (2, 1))
        labels = [r[0] for r in self.conn.execute("SELECT label FROM quick_filters ORDER BY position")]
        self.assertEqual(labels, ["One of a kind", *(rule["label"] for rule in QUICK_FILTERS.values())])


if __name__ == "__main__":
    unittest.main()

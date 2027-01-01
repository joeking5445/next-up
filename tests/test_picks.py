"""Tests for ranking tonight's picks. Fake TMDB, in-memory database, no internet."""

import unittest
from datetime import datetime, timedelta, timezone

from next_up import db
from next_up.picks import (award_line, build_picks, final_score, is_fresh, quality, rank, reason, refresh_links,
                           rt_scores, score_label, taste_match)
from tests.fakes import FakeTmdb, show

WEIGHTS = {"rotten_tomatoes": 50, "imdb": 30, "metacritic": 20}


def catalog_title(tmdb_id, rt=None, imdb=None, meta=None, kind="tv", title=None):
    return {"kind": kind, "tmdb_id": tmdb_id, "title": title or f"Show {tmdb_id}", "year": "2020",
            "rt_score": rt, "imdb_score": imdb, "metacritic_score": meta, "services": "Netflix", "poster_url": None}


class QualityTest(unittest.TestCase):
    def test_weighted_average(self):
        self.assertEqual(quality(catalog_title(1, rt=90, imdb=80, meta=70), WEIGHTS), 83)

    def test_missing_scores_are_left_out(self):
        self.assertEqual(quality(catalog_title(1, imdb=80), WEIGHTS), 80)
        self.assertEqual(quality(catalog_title(1, rt=90, imdb=80), WEIGHTS), 86)

    def test_no_scores_means_no_quality(self):
        self.assertIsNone(quality(catalog_title(1), WEIGHTS))

    def test_zero_weight_ignores_a_score(self):
        self.assertEqual(quality(catalog_title(1, rt=90, imdb=50), {"rotten_tomatoes": 0, "imdb": 1, "metacritic": 0}), 50)


class TasteMatchTest(unittest.TestCase):
    def test_no_links_is_no_match(self):
        self.assertEqual(taste_match([]), 0)

    def test_one_loved_is_half(self):
        self.assertEqual(taste_match(["loved"]), 50)

    def test_one_liked_is_a_quarter(self):
        self.assertEqual(taste_match(["liked"]), 25)

    def test_caps_at_full(self):
        self.assertEqual(taste_match(["loved", "loved", "loved"]), 100)

    def test_full_match_doubles_the_score(self):
        self.assertEqual(final_score(80, 100), 160)
        self.assertEqual(final_score(80, 0), 80)


class WordsTest(unittest.TestCase):
    def test_reason_prefers_loved(self):
        because = [{"title": "Ozark", "rating": "liked"}, {"title": "Breaking Bad", "rating": "loved"}]
        self.assertEqual(reason(because), "Because you loved Breaking Bad")

    def test_reason_with_many(self):
        because = [{"title": t, "rating": "loved"} for t in ("A", "B", "C", "D")]
        self.assertEqual(reason(because), "Because you loved A, B and 2 more")

    def test_reason_without_links(self):
        self.assertEqual(reason([]), "Highly rated on your services")

    def test_score_label(self):
        self.assertEqual(score_label(catalog_title(1, rt=94, imdb=85)),
                         "RT critics 94%, RT audience: not checked yet, IMDb 8.5")

    def test_card_names_only_a_big_award_that_was_won(self):
        for awards, line in [("Won 4 Oscars. 157 wins & 220 nominations total", "Won 4 Oscars"),
                             ("Won 2 BAFTA 5 wins & 16 nominations total", "Won 2 BAFTA"),
                             ("Nominated for 1 Oscar. 3 wins total", None), ("3 wins & 5 nominations", None), (None, None)]:
            self.assertEqual(award_line({"awards": awards}), line)

    def test_score_label_always_has_both_rt_scores(self):
        title = {**catalog_title(1, rt=63), "rt_audience_score": 78, "rt_checked_at": "2026-12-26"}
        self.assertEqual(score_label(title), "RT critics 63%, RT audience 78%")
        title["imdb_score"] = 73
        self.assertEqual(rt_scores(title), "RT critics 63%, RT audience 78%")  # the card leaves IMDb out
        title.update(rt_score=None, rt_audience_score=None, imdb_score=77)
        self.assertEqual(score_label(title), "RT critics: no score, RT audience: no score, IMDb 7.7")


class RankTest(unittest.TestCase):
    def test_taste_beats_slightly_higher_quality(self):
        catalog = [catalog_title(1, rt=95), catalog_title(2, rt=80)]
        links = {("tv", 2): [{"title": "Breaking Bad", "rating": "loved"}]}
        self.assertEqual([p["tmdb_id"] for p in rank(catalog, links, set(), WEIGHTS)], [2, 1])

    def test_already_rated_titles_are_left_out(self):
        picks = rank([catalog_title(1, rt=90), catalog_title(2, rt=80)], {}, {("tv", 1)}, WEIGHTS)
        self.assertEqual([p["tmdb_id"] for p in picks], [2])

    def test_kind_filter(self):
        catalog = [catalog_title(1, rt=90), catalog_title(2, rt=80, kind="movie")]
        self.assertEqual([p["tmdb_id"] for p in rank(catalog, {}, set(), WEIGHTS, kind="movie")], [2])

    def test_titles_without_scores_are_skipped(self):
        self.assertEqual(rank([catalog_title(1)], {}, set(), WEIGHTS), [])

    def test_count(self):
        catalog = [catalog_title(n, rt=50 + n) for n in range(20)]
        self.assertEqual(len(rank(catalog, {}, set(), WEIGHTS, count=10)), 10)

    def test_changing_weights_changes_the_order(self):
        catalog = [catalog_title(1, rt=95, imdb=60), catalog_title(2, rt=70, imdb=90)]
        rt_first = {"rotten_tomatoes": 90, "imdb": 10, "metacritic": 0}
        imdb_first = {"rotten_tomatoes": 10, "imdb": 90, "metacritic": 0}
        self.assertEqual(rank(catalog, {}, set(), rt_first)[0]["tmdb_id"], 1)
        self.assertEqual(rank(catalog, {}, set(), imdb_first)[0]["tmdb_id"], 2)


class BuildPicksTest(unittest.TestCase):
    """The whole path: ratings and catalog in the database, fake TMDB."""

    def setUp(self):
        self.conn = db.connect(":memory:")
        breaking_bad = show(1396, "Breaking Bad")
        db.save_rating(self.conn, breaking_bad, "loved")
        db.save_rating(self.conn, show(60059, "Better Call Saul"), db.NOT_SEEN)
        db.save_rating(self.conn, show(500, "Already Seen"), "meh")
        titles = [{**show(n, name), "watchmode_id": n, "imdb_id": f"tt{n}", "service": "Netflix"}
                  for n, name in ((60059, "Better Call Saul"), (500, "Already Seen"), (700, "Other Show"))]
        db.replace_service_titles(self.conn, "Netflix", titles)
        for n, rt in ((60059, 90), (500, 99), (700, 92)):
            db.save_scores(self.conn, "tv", n, {"rotten_tomatoes": rt})
        self.client = FakeTmdb({"Breaking Bad": [show(60059, "Better Call Saul")]})

    def test_loved_link_ranks_first_and_unseen_is_allowed(self):
        picks = build_picks(self.conn, self.client)
        self.assertEqual(picks[0]["title"], "Better Call Saul")
        self.assertEqual(picks[0]["reason"], "Because you loved Breaking Bad")

    def test_rated_title_is_left_out(self):
        self.assertNotIn("Already Seen", [p["title"] for p in build_picks(self.conn, self.client)])

    def test_missing_posters_are_filled(self):
        self.assertTrue(all(p["poster_url"] for p in build_picks(self.conn, self.client)))

    def test_links_are_not_fetched_again_while_fresh(self):
        self.assertEqual(refresh_links(self.conn, self.client), 1)
        self.assertEqual(refresh_links(self.conn, self.client), 0)


class FreshTest(unittest.TestCase):
    def test_fresh_and_stale(self):
        now = datetime.now(timezone.utc)
        self.assertTrue(is_fresh((now - timedelta(days=1)).isoformat()))
        self.assertFalse(is_fresh((now - timedelta(days=8)).isoformat()))
        self.assertFalse(is_fresh(None))


if __name__ == "__main__":
    unittest.main()

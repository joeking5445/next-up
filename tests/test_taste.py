"""Tests for the taste profile and the hide-and-seek taste test. No internet."""

import unittest

from next_up import db
from next_up.evaluate import best, report, run
from next_up.picks import build_picks, rank, reason
from next_up.taste import Profile, features, label
from tests.fakes import FakeTmdb, show

WEIGHTS = {"rotten_tomatoes": 50, "imdb": 30, "metacritic": 20}


def t(n, genres="", keywords="", rating=None, rt=80):
    title = {"kind": "tv", "tmdb_id": n, "title": f"Show {n}", "genres": genres, "keywords": keywords,
             "year": "2020", "rt_score": rt, "imdb_score": None, "metacritic_score": None,
             "services": "Netflix", "poster_url": None}
    if rating:
        title["rating"] = rating
    return title


class FeaturesTest(unittest.TestCase):
    def test_genres_and_keywords(self):
        self.assertEqual(features(t(1, "Documentary", "NFL, coach")), {"genre:Documentary", "kw:nfl", "kw:coach"})
        self.assertEqual(label("genre:Documentary"), "documentary")
        self.assertEqual(features(t(1)), set())


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.rated = [t(1, "Documentary", "nfl", "loved"), t(2, "Documentary", "nfl, coach", "loved"),
                      t(3, "Animation", "talking animals", "bailed")]
        self.corpus = self.rated + [t(n, "Drama", "based on novel or book") for n in range(10, 40)]
        self.profile = Profile.build(self.rated, self.corpus)

    def test_loved_features_are_positive_and_bailed_negative(self):
        self.assertGreater(self.profile.affinity["kw:nfl"], 0)
        self.assertLess(self.profile.affinity["genre:Animation"], 0)

    def test_smoothing_keeps_one_title_modest(self):
        # Two loved titles with nfl: 4 / (2 + 2) = 1.0. One with coach: 2 / (1 + 2).
        self.assertAlmostEqual(self.profile.affinity["kw:nfl"], 1.0)
        self.assertAlmostEqual(self.profile.affinity["kw:coach"], 2 / 3)

    def test_rare_features_count_more_than_common(self):
        self.assertGreater(self.profile.idf["kw:nfl"], self.profile.idf["kw:based on novel or book"])

    def test_scores_stay_between_minus_one_and_one(self):
        liked, top = self.profile.score(t(50, "Documentary", "nfl, coach"))
        disliked, _ = self.profile.score(t(51, "Animation", "talking animals"))
        self.assertTrue(0 < liked <= 1 and -1 <= disliked < 0)
        self.assertEqual(top[0], "kw:nfl")

    def test_unknown_title_is_neutral(self):
        self.assertEqual(self.profile.score(t(52, "Western", "cowboy"))[0], 0)


class RankWithProfileTest(unittest.TestCase):
    def setUp(self):
        rated = [t(1, "Documentary", "nfl", "loved"), t(2, "Documentary", "nfl", "loved"),
                 t(3, "Animation", "talking animals", "bailed"), t(4, "Animation", "talking animals", "bailed")]
        self.catalog = [t(10, "Documentary", "nfl", rt=80), t(11, "Drama", "lawyer", rt=85),
                        t(12, "Animation", "talking animals", rt=90)]
        self.profile = Profile.build(rated, rated + self.catalog)

    def test_profile_reorders_and_explains(self):
        picks = rank(self.catalog, {}, set(), WEIGHTS, profile=self.profile, profile_weight=1.0)
        self.assertEqual([p["tmdb_id"] for p in picks], [10, 11, 12])
        self.assertEqual(picks[0]["reason"], "Fits your taste for nfl and documentary")
        self.assertLess(picks[2]["score"], 90)

    def test_links_lead_and_the_profile_adds_on_top(self):
        links = {("tv", 11): [{"title": "Suits", "rating": "loved", "from": ("tv", 99)}]}
        picks = rank(self.catalog, links, set(), WEIGHTS, profile=self.profile, profile_weight=0.25)
        # A loved link (+50%) outweighs a quarter-weight profile boost.
        self.assertEqual(picks[0]["tmdb_id"], 11)
        self.assertEqual(picks[0]["reason"], "Because you loved Suits")

    def test_without_a_profile_nothing_changes(self):
        self.assertEqual([p["tmdb_id"] for p in rank(self.catalog, {}, set(), WEIGHTS)], [12, 11, 10])

    def test_loved_link_reason_comes_first(self):
        because = [{"title": "Hard Knocks", "rating": "loved"}]
        self.assertEqual(reason(because, 0.9, ["kw:nfl"]), "Because you loved Hard Knocks")


class BuildPicksTest(unittest.TestCase):
    def test_whole_path_uses_ratings_for_the_profile(self):
        conn = db.connect(":memory:")
        for n in (1, 2):
            db.save_rating(conn, show(n), "loved")
        # Plenty of other titles, so "nfl" is rare enough to mean something.
        titles = [{**show(n), "watchmode_id": n, "imdb_id": f"tt{n}"} for n in [10, 11] + list(range(30, 60))]
        db.replace_service_titles(conn, "Netflix", titles)
        db.save_scores(conn, "tv", 10, {"rotten_tomatoes": 80})
        db.save_scores(conn, "tv", 11, {"rotten_tomatoes": 85})
        client = FakeTmdb(genres={1: "Documentary", 2: "Documentary", 10: "Documentary", 11: "Drama"},
                          keywords={1: "nfl", 2: "nfl", 10: "nfl", 11: "lawyer",
                                    **{n: f"topic {n}" for n in range(30, 60)}})
        picks = build_picks(conn, client)
        self.assertEqual(picks[0]["tmdb_id"], 10)
        self.assertIn("nfl", picks[0]["reason"])


class TasteTestTest(unittest.TestCase):
    def setUp(self):
        self.rated = [t(n, "Documentary", "nfl, football", "loved") for n in range(1, 9)]
        self.rated += [t(n, "Animation", "talking animals", "bailed") for n in range(20, 24)]
        self.catalog = [t(n, "Drama", f"topic {n}") for n in range(100, 160)]
        self.catalog += [t(n, "Animation", "talking animals") for n in range(200, 220)]

    def test_profile_finds_hidden_favorites_better_than_links_alone(self):
        results = run(self.rated, self.catalog, {})
        self.assertGreater(results[best(results)], results["old"])
        self.assertEqual(len(results), 1 + 4 * 3)

    def test_same_seed_same_answer(self):
        self.assertEqual(run(self.rated, self.catalog, {}), run(self.rated, self.catalog, {}))

    def test_too_few_loved_titles(self):
        self.assertIsNone(run(self.rated[:3], self.catalog, {}))
        self.assertIn("at least 4", report(None))

    def test_report_marks_the_best_setting(self):
        results = {"old": 0.6, (0.1, 3): 0.62, (0.1, 5): 0.7, (0.5, 3): 0.7, (0.5, 5): 0.4}
        text = report(results)
        self.assertEqual(best(results), (0.1, 5))  # a tie goes to the smaller weight
        self.assertIn("Old ranking (TMDB links only): 60%", text)
        self.assertIn("Best: weight 0.1, strength 5 at 70% (marked *), which beats the old ranking.", text)

    def test_report_says_when_nothing_beats_the_old_ranking(self):
        self.assertIn("does not beat", report({"old": 0.64, (0.25, 5): 0.5}))


if __name__ == "__main__":
    unittest.main()


class FairTiesTest(unittest.TestCase):
    def test_old_ranking_with_no_signal_does_not_win_by_list_order(self):
        rated = [t(n, "Documentary", "nfl", "loved") for n in range(1, 9)]
        catalog = [t(n, "Drama", f"topic {n}") for n in range(100, 400)]
        # No links and no shared features: the old ranking is pure chance,
        # so finding the hidden favorites should be rare, not certain.
        self.assertLess(run(rated, catalog, {})["old"], 0.5)

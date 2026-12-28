"""Tests for "Why I liked it": what you say you liked steers the ranking. No internet."""

import unittest

from next_up import cloud, db
from next_up.picks import rank, reason
from next_up.taste import Profile, taste_words
from tests.fakes import show
from tests.test_taste import WEIGHTS, t

OTHERS = [t(n, "Drama", f"topic {n}") for n in range(100, 130)]


def loved(*reasons, rating="loved"):
    return {**t(1, "Drama", "heist, small town", rating), "reasons": list(reasons)}


class ReasonsInProfileTest(unittest.TestCase):
    def test_the_reason_counts_more_than_the_titles_other_words(self):
        profile = Profile.build([loved("kw:heist")], OTHERS, reason_boost=2)
        # Noticed once: 2 / (1 + 2). Said too, counting as two more: 6 / (3 + 2).
        self.assertAlmostEqual(profile.affinity["kw:small town"], 2 / 3)
        self.assertAlmostEqual(profile.affinity["kw:heist"], 6 / 5)

    def test_a_word_tmdb_never_tagged_still_counts(self):
        profile = Profile.build([loved("kw:underdog")], OTHERS)
        self.assertGreater(profile.score(t(2, "", "underdog"))[0], 0)

    def test_reasons_stop_counting_if_the_rating_turns_bad(self):
        profile = Profile.build([loved("kw:heist", rating="bailed")], OTHERS)
        self.assertLess(profile.affinity["kw:heist"], 0)
        self.assertEqual(profile.chosen, frozenset())

    def test_zero_boost_ignores_reasons(self):
        with_reason = Profile.build([loved("kw:heist")], OTHERS, reason_boost=0)
        self.assertEqual(with_reason.affinity, Profile.build([loved()], OTHERS).affinity)

    def test_a_reason_lifts_the_matching_pick_and_explains_it(self):
        heist, town = t(10, "Drama", "heist"), t(11, "Drama", "small town")
        catalog = [heist, town] + OTHERS

        def order(*reasons):
            rated = [loved(*reasons)]
            return rank([heist, town], {}, set(), WEIGHTS, profile=Profile.build(rated, catalog))

        self.assertEqual(order("kw:heist")[0]["tmdb_id"], 10)
        self.assertEqual(order("kw:small town")[0]["tmdb_id"], 11)
        self.assertEqual(order("kw:heist")[0]["reason"], "You said you like heist")

    def test_reason_wording_with_a_loved_link(self):
        because = [{"title": "Foundation", "rating": "loved"}]
        self.assertEqual(reason(because, said=["kw:space opera"]),
                         "Because you loved Foundation, and you said you like space opera")


class TasteWordsTest(unittest.TestCase):
    def test_rare_words_and_noise_are_left_out(self):
        catalog = [t(n, "Drama", "heist, amused, based on comic") for n in range(3)] + [t(9, "Drama", "rare topic")]
        self.assertEqual(taste_words(catalog), [{"feature": "genre:Drama", "label": "drama", "titles": 4},
                                                {"feature": "kw:heist", "label": "heist", "titles": 3}])


class SavedReasonsTest(unittest.TestCase):
    def test_rated_titles_carry_their_reasons(self):
        conn = db.connect(":memory:")
        self.addCleanup(conn.close)
        db.save_rating(conn, show(1), "loved")
        db.save_rating(conn, show(2), "loved")
        conn.execute("INSERT INTO rating_reasons VALUES ('me', 'tv', 1, 'kw:heist', 'now')")
        found = {title["tmdb_id"]: title["reasons"] for title in db.rated_titles(conn)}
        self.assertEqual(found, {1: ["kw:heist"], 2: []})

    def test_the_nightly_job_never_overwrites_reasons(self):
        # Copied down, never up, so removing one on the phone sticks.
        self.assertIn("rating_reasons", cloud.WEBSITE_ONLY_TABLES)
        self.assertIn("taste_words", cloud.REPLACED_TABLES)


if __name__ == "__main__":
    unittest.main()

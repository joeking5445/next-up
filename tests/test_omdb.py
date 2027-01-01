"""Tests for turning an OMDb answer into scores. No internet or key needed."""

import unittest

from next_up.omdb import extract_awards, extract_scores
from next_up.seeds import SEED_TITLES, VALID_RATINGS

MOVIE_ANSWER = {
    "Title": "Example Movie",
    "Response": "True",
    "Ratings": [
        {"Source": "Internet Movie Database", "Value": "8.1/10"},
        {"Source": "Rotten Tomatoes", "Value": "93%"},
        {"Source": "Metacritic", "Value": "88/100"},
    ],
}

SERIES_ANSWER = {
    "Title": "Example Series",
    "Response": "True",
    "Ratings": [{"Source": "Internet Movie Database", "Value": "9.5/10"}],
}


class ExtractScoresTest(unittest.TestCase):
    def test_movie_with_all_three_scores(self):
        self.assertEqual(
            extract_scores(MOVIE_ANSWER),
            {"imdb": "8.1/10", "rotten_tomatoes": "93%", "metacritic": "88/100"},
        )

    def test_missing_scores_come_back_as_none(self):
        scores = extract_scores(SERIES_ANSWER)
        self.assertEqual(scores["imdb"], "9.5/10")
        self.assertIsNone(scores["rotten_tomatoes"])
        self.assertIsNone(scores["metacritic"])

    def test_answer_with_no_ratings(self):
        self.assertEqual(
            extract_scores({"Response": "True"}),
            {"imdb": None, "rotten_tomatoes": None, "metacritic": None},
        )

    def test_unknown_sources_are_ignored(self):
        answer = {"Ratings": [{"Source": "Some Other Site", "Value": "5 stars"}]}
        self.assertNotIn("Some Other Site", extract_scores(answer))


class ExtractAwardsTest(unittest.TestCase):
    def test_summary_is_kept_as_is(self):
        text = "Won 4 Oscars. 157 wins & 220 nominations total"
        self.assertEqual(extract_awards({"Awards": text}), text)

    def test_run_together_halves_are_split(self):
        self.assertEqual(extract_awards({"Awards": "Won 1 BAFTA Award5 wins & 3 nominations total"}),
                         "Won 1 BAFTA Award. 5 wins & 3 nominations total")
        self.assertEqual(extract_awards({"Awards": "Won 2 BAFTA 5 wins & 16 nominations total"}),
                         "Won 2 BAFTA. 5 wins & 16 nominations total")

    def test_no_awards(self):
        for record in ({}, {"Awards": "N/A"}, {"Awards": ""}, {"Awards": None}):
            self.assertIsNone(extract_awards(record))


class SeedTitlesTest(unittest.TestCase):
    def test_every_seed_has_a_valid_rating(self):
        for seed in SEED_TITLES:
            self.assertIn(seed["rating"], VALID_RATINGS, seed["title"])

    def test_no_duplicate_seeds(self):
        titles = [seed["title"] for seed in SEED_TITLES]
        self.assertEqual(len(titles), len(set(titles)))


if __name__ == "__main__":
    unittest.main()


class ToNumberTest(unittest.TestCase):
    def test_imdb_out_of_ten(self):
        from next_up.omdb import to_number
        self.assertEqual(to_number("9.5/10"), 95)

    def test_rotten_tomatoes_percent(self):
        from next_up.omdb import to_number
        self.assertEqual(to_number("96%"), 96)

    def test_metacritic_out_of_hundred(self):
        from next_up.omdb import to_number
        self.assertEqual(to_number("88/100"), 88)

    def test_missing_or_odd_values(self):
        from next_up.omdb import to_number
        for value in (None, "", "N/A", "great", "x/10"):
            self.assertIsNone(to_number(value), value)

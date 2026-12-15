"""Tests for checking what the page sends before it gets saved."""

import json
import unittest

from next_up.app import parse_ratings


def body(*items):
    return json.dumps({"ratings": list(items)}).encode()


GOOD = {"kind": "tv", "tmdb_id": 1396, "title": "Breaking Bad", "year": "2008", "poster_url": None, "rating": "loved"}


class ParseRatingsTest(unittest.TestCase):
    def test_good_rating(self):
        [(title, rating)] = parse_ratings(body(GOOD))
        self.assertEqual((title["title"], rating), ("Breaking Bad", "loved"))

    def test_not_seen_is_allowed(self):
        [(_, rating)] = parse_ratings(body({**GOOD, "rating": "not_seen"}))
        self.assertEqual(rating, "not_seen")

    def test_unknown_rating_is_refused(self):
        with self.assertRaises(ValueError):
            parse_ratings(body({**GOOD, "rating": "amazing"}))

    def test_missing_title_is_refused(self):
        with self.assertRaises(ValueError):
            parse_ratings(body({**GOOD, "title": ""}))

    def test_text_id_is_refused(self):
        with self.assertRaises(ValueError):
            parse_ratings(body({**GOOD, "tmdb_id": "1396"}))

    def test_ratings_must_be_a_list(self):
        with self.assertRaises(ValueError):
            parse_ratings(json.dumps({"ratings": "loved"}).encode())

    def test_not_json_is_refused(self):
        with self.assertRaises(ValueError):
            parse_ratings(b"not json")

    def test_extra_fields_are_dropped(self):
        [(title, _)] = parse_ratings(body({**GOOD, "sneaky": "value"}))
        self.assertNotIn("sneaky", title)


if __name__ == "__main__":
    unittest.main()

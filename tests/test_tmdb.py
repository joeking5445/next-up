"""Tests for reading TMDB answers. No internet or key needed."""

import unittest

from next_up.tmdb import POSTER_URL, parse_results


class ParseResultsTest(unittest.TestCase):
    def test_tv_fields(self):
        payload = {"results": [{"id": 1396, "name": "Breaking Bad", "first_air_date": "2008-01-20", "poster_path": "/bb.jpg"}]}
        self.assertEqual(parse_results(payload, "tv"), [{
            "kind": "tv", "tmdb_id": 1396, "title": "Breaking Bad", "year": "2008", "poster_url": f"{POSTER_URL}/bb.jpg",
        }])

    def test_movie_fields(self):
        payload = {"results": [{"id": 872585, "title": "Oppenheimer", "release_date": "2023-07-19", "poster_path": None}]}
        result = parse_results(payload, "movie")[0]
        self.assertEqual((result["title"], result["year"], result["poster_url"]), ("Oppenheimer", "2023", None))

    def test_missing_date_gives_no_year(self):
        payload = {"results": [{"id": 5, "name": "Untitled Show", "first_air_date": ""}]}
        self.assertIsNone(parse_results(payload, "tv")[0]["year"])

    def test_items_without_a_name_are_skipped(self):
        payload = {"results": [{"id": 7}, {"id": 8, "name": "Real Show"}]}
        self.assertEqual([t["tmdb_id"] for t in parse_results(payload, "tv")], [8])

    def test_empty_answer(self):
        self.assertEqual(parse_results({}, "tv"), [])


if __name__ == "__main__":
    unittest.main()

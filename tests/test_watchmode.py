"""Tests for reading Watchmode answers. No internet or key needed."""

import unittest

from next_up.watchmode import parse_leaving, parse_list_titles, parse_releases, tmdb_kind
from tests.fakes import wm_title

SERVICES = {203: "Netflix", 26: "Prime Video"}


class ListTitlesTest(unittest.TestCase):
    def test_fields(self):
        [title] = parse_list_titles({"titles": [wm_title(1396)]}, "Netflix")
        self.assertEqual(title, {"kind": "tv", "tmdb_id": 1396, "watchmode_id": 6396, "imdb_id": "tt0001396",
                                 "title": "Title 1396", "year": "2020", "service": "Netflix"})

    def test_titles_without_tmdb_id_are_skipped(self):
        payload = {"titles": [{**wm_title(1), "tmdb_id": None}, wm_title(2)]}
        self.assertEqual([t["tmdb_id"] for t in parse_list_titles(payload, "Netflix")], [2])

    def test_empty_answer(self):
        self.assertEqual(parse_list_titles({}, "Netflix"), [])


class KindTest(unittest.TestCase):
    def test_uses_tmdb_type(self):
        self.assertEqual(tmdb_kind({"tmdb_type": "movie"}), "movie")

    def test_falls_back_to_watchmode_type(self):
        self.assertEqual(tmdb_kind({"type": "movie"}), "movie")
        self.assertEqual(tmdb_kind({"type": "tv_miniseries"}), "tv")


class ReleasesTest(unittest.TestCase):
    def test_keeps_only_your_services(self):
        payload = {"releases": [
            {"title": "Mine", "source_id": 203, "tmdb_type": "tv", "tmdb_id": 1, "season_number": 2,
             "source_release_date": "2026-12-20", "poster_url": None},
            {"title": "Not mine", "source_id": 999, "tmdb_type": "movie", "tmdb_id": 2},
        ]}
        [release] = parse_releases(payload, SERVICES)
        self.assertEqual((release["title"], release["service"], release["season"]), ("Mine", "Netflix", 2))


class LeavingTest(unittest.TestCase):
    def test_keeps_only_your_services(self):
        payload = {"leaving_dates": [
            {"title": "Inception", "provider_id": 203, "leaving_date": "2026-12-31", "season": None},
            {"title": "Elsewhere", "provider_id": 444, "leaving_date": "2026-12-30", "season": None},
        ]}
        self.assertEqual(parse_leaving(payload, SERVICES),
                         [{"title": "Inception", "season": None, "service": "Netflix", "leaving_date": "2026-12-31"}])


if __name__ == "__main__":
    unittest.main()

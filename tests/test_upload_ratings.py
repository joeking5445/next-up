"""Tests for the one-time ratings upload. No internet."""

import unittest

from next_up import db
from next_up.upload_ratings import batches, rating_payloads
from tests.fakes import show


class UploadTest(unittest.TestCase):
    def test_payloads_include_title_details(self):
        conn = db.connect(":memory:")
        db.save_rating(conn, show(1396, "Breaking Bad"), "loved")
        db.save_rating(conn, show(7, "Skipped"), db.NOT_SEEN)
        payloads = sorted(rating_payloads(conn), key=lambda p: p["tmdb_id"])
        self.assertEqual([(p["title"], p["rating"]) for p in payloads], [("Skipped", "not_seen"), ("Breaking Bad", "loved")])
        self.assertEqual(set(payloads[0]), {"kind", "tmdb_id", "title", "year", "poster_url", "rating"})

    def test_batches(self):
        self.assertEqual([len(b) for b in batches(list(range(250)))], [100, 100, 50])
        self.assertEqual(batches([]), [])


if __name__ == "__main__":
    unittest.main()

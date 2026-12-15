"""Tests for saving titles and ratings, using a throwaway in-memory database."""

import unittest

from next_up import db
from tests.fakes import show


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect(":memory:")

    def test_save_and_count(self):
        db.save_rating(self.conn, show(1), "loved")
        db.save_rating(self.conn, show(2), "meh")
        db.save_rating(self.conn, show(3), db.NOT_SEEN)
        counts = db.rating_counts(self.conn)
        self.assertEqual((counts["loved"], counts["meh"], counts[db.NOT_SEEN], counts["liked"]), (1, 1, 1, 0))

    def test_unknown_rating_is_refused(self):
        with self.assertRaises(ValueError):
            db.save_rating(self.conn, show(1), "amazing")

    def test_new_rating_replaces_old(self):
        db.save_rating(self.conn, show(1), "liked")
        db.save_rating(self.conn, show(1), "bailed")
        self.assertEqual(db.rating_counts(self.conn)["bailed"], 1)
        self.assertEqual(db.rating_counts(self.conn)["liked"], 0)

    def test_replace_false_keeps_existing_rating(self):
        db.save_rating(self.conn, show(1), "bailed")
        db.save_rating(self.conn, show(1), "loved", replace=False)
        self.assertEqual(db.rating_counts(self.conn)["bailed"], 1)

    def test_taste_titles_are_loved_then_liked_only(self):
        db.save_rating(self.conn, show(1, "Liked One"), "liked")
        db.save_rating(self.conn, show(2, "Loved One"), "loved")
        db.save_rating(self.conn, show(3, "Meh One"), "meh")
        db.save_rating(self.conn, show(4, "Unseen"), db.NOT_SEEN)
        self.assertEqual([t["title"] for t in db.taste_titles(self.conn)], ["Loved One", "Liked One"])

    def test_viewers_are_kept_separate(self):
        db.save_rating(self.conn, show(1), "loved", viewer="me")
        db.save_rating(self.conn, show(1), "bailed", viewer="second")
        self.assertEqual(db.rating_counts(self.conn, "me")["loved"], 1)
        self.assertEqual(db.rating_counts(self.conn, "second")["bailed"], 1)

    def test_rated_keys_include_not_seen(self):
        db.save_rating(self.conn, show(9), db.NOT_SEEN)
        self.assertIn(("tv", 9), db.rated_keys(self.conn))


if __name__ == "__main__":
    unittest.main()

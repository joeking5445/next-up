"""Tests for descriptions, genres and "Not my genre". Fake TMDB, no internet."""

import json
import unittest

from next_up import cloud, db
from next_up.app import parse_dismissal, parse_undo
from next_up.picks import add_details, build_picks, rank
from next_up.tmdb import length_label, parse_details
from tests.fakes import FakeD1, FakeTmdb, show

WEIGHTS = {"rotten_tomatoes": 50, "imdb": 30, "metacritic": 20}

TV_ANSWER = {
    "id": 1396, "name": "Breaking Bad", "first_air_date": "2008-01-20", "poster_path": "/bb.jpg",
    "overview": "  A chemistry teacher turns to crime.  ", "number_of_seasons": 5,
    "genres": [{"id": 18, "name": "Drama"}, {"id": 80, "name": "Crime"}],
    "external_ids": {"imdb_id": "tt0903747"},
    "videos": {"results": [
        {"site": "YouTube", "type": "Teaser", "key": "teaser"},
        {"site": "YouTube", "type": "Trailer", "key": "fan", "official": False},
        {"site": "YouTube", "type": "Trailer", "key": "official", "official": True},
    ]},
}


class ParseDetailsTest(unittest.TestCase):
    def test_tv_details(self):
        found = parse_details(TV_ANSWER, "tv")
        self.assertEqual(found["overview"], "A chemistry teacher turns to crime.")
        self.assertEqual(found["genres"], "Drama, Crime")
        self.assertEqual(found["imdb_id"], "tt0903747")
        self.assertEqual(found["trailer_key"], "official")
        self.assertEqual(found["length"], "5 seasons")

    def test_movie_fields(self):
        found = parse_details({"id": 155, "title": "The Dark Knight", "runtime": 152, "imdb_id": "tt0468569"}, "movie")
        self.assertEqual((found["length"], found["imdb_id"], found["trailer_key"], found["genres"]),
                         ("2h 32m", "tt0468569", None, None))

    def test_lengths(self):
        self.assertEqual(length_label({"runtime": 45}, "movie"), "45m")
        self.assertEqual(length_label({"number_of_seasons": 1}, "tv"), "1 season")
        self.assertIsNone(length_label({}, "tv"))

    def test_empty_answer(self):
        self.assertIsNone(parse_details({}, "tv"))


class AddDetailsTest(unittest.TestCase):
    def test_looked_up_once_then_saved(self):
        conn = db.connect(":memory:")
        client = FakeTmdb()
        add_details(conn, client, [show(1)])
        titles = add_details(conn, client, [show(1)])
        self.assertEqual(client.detail_calls, 1)
        self.assertEqual(titles[0]["overview"], "About title 1.")
        self.assertEqual(titles[0]["trailer_url"], "https://www.youtube.com/watch?v=key1")
        self.assertEqual(titles[0]["imdb_url"], "https://www.imdb.com/title/tt0000001/")


def catalog_title(tmdb_id, rt, genres=None):
    return {"kind": "tv", "tmdb_id": tmdb_id, "title": f"Show {tmdb_id}", "year": "2020", "rt_score": rt,
            "imdb_score": None, "metacritic_score": None, "services": "Netflix", "poster_url": None, "genres": genres}


class GenrePenaltyTest(unittest.TestCase):
    def test_turned_down_genre_counts_half(self):
        catalog = [catalog_title(1, 90, "Animation, Comedy"), catalog_title(2, 60, "Drama")]
        picks = rank(catalog, {}, set(), WEIGHTS, disliked={"Animation"})
        self.assertEqual([(p["tmdb_id"], p["score"]) for p in picks], [(2, 60), (1, 45)])

    def test_no_dislikes_no_change(self):
        self.assertEqual(rank([catalog_title(1, 90, "Animation")], {}, set(), WEIGHTS)[0]["score"], 90)

    def test_whole_path_with_a_turned_down_genre(self):
        conn = db.connect(":memory:")
        titles = [{**show(n), "watchmode_id": n, "imdb_id": f"tt{n}"} for n in (1, 2)]
        db.replace_service_titles(conn, "Netflix", titles)
        db.save_scores(conn, "tv", 1, {"rotten_tomatoes": 95})
        db.save_scores(conn, "tv", 2, {"rotten_tomatoes": 70})
        db.dismiss(conn, show(9), "not_my_genre", genres=["Animation"])
        client = FakeTmdb(genres={1: "Animation", 2: "Drama"})
        self.assertEqual([p["tmdb_id"] for p in build_picks(conn, client)], [2, 1])
        db.undo_genre(conn, "Animation")
        self.assertEqual([p["tmdb_id"] for p in build_picks(conn, client)], [1, 2])


class NotMyGenreTest(unittest.TestCase):
    def test_saves_genres_and_hides_the_title(self):
        conn = db.connect(":memory:")
        db.dismiss(conn, show(1), "not_my_genre", genres=["Animation", "Family"])
        self.assertEqual(db.disliked_genres(conn), {"Animation", "Family"})
        self.assertIn(("tv", 1), db.hidden_keys(conn))

    def test_undo_brings_it_back_but_keeps_earlier_genres(self):
        conn = db.connect(":memory:")
        db.dismiss(conn, show(1), "not_my_genre", genres=["Family"])
        added = db.dismiss(conn, show(2), "not_my_genre", genres=["Animation", "Family"])
        self.assertEqual(added, ["Animation"])
        db.undo_dismissal(conn, "tv", 2, genres=added)
        self.assertEqual(db.disliked_genres(conn), {"Family"})
        self.assertEqual(db.hidden_keys(conn), {("tv", 1)})

    def test_undo_request_is_checked(self):
        title, genres = parse_undo(json.dumps({**show(1), "genres": ["Animation"]}).encode())
        self.assertEqual((title["tmdb_id"], genres), (1, ["Animation"]))
        with self.assertRaises(ValueError):
            parse_undo(json.dumps({**show(1), "genres": "Animation"}).encode())
        with self.assertRaises(ValueError):
            parse_undo(b"{}")

    def test_needs_a_genre(self):
        with self.assertRaises(ValueError):
            db.dismiss(db.connect(":memory:"), show(1), "not_my_genre")

    def test_page_request_is_checked(self):
        body = lambda **extra: json.dumps({**show(1), "reason": "not_my_genre", **extra}).encode()
        self.assertEqual(parse_dismissal(body(genres=["Animation"]))[2], ["Animation"])
        for bad in ({}, {"genres": []}, {"genres": [5]}, {"genres": "Animation"}):
            with self.assertRaises(ValueError):
                parse_dismissal(body(**bad))


class CloudTest(unittest.TestCase):
    def test_details_go_up_and_genre_choices_do_not(self):
        d1 = FakeD1()
        cloud.ensure_schema(d1)
        local = db.connect(":memory:")
        cloud.copy_down(d1, local)
        add_details(local, FakeTmdb(), [show(1)])
        db.dismiss(local, show(2), "not_my_genre", genres=["Animation"])
        cloud.copy_up(local, d1)
        self.assertEqual(d1.query("SELECT COUNT(*) AS n FROM title_details")[0]["n"], 1)
        self.assertEqual(d1.query("SELECT COUNT(*) AS n FROM genre_dislikes")[0]["n"], 0)


if __name__ == "__main__":
    unittest.main()

"""Tests for copying between D1 and a local file, and for the nightly job.
D1 is faked with an in-memory SQLite database. No internet."""

import json
import unittest

from next_up import cloud, db
from next_up.nightly import run_nightly
from next_up.seeds import SEED_TITLES
from tests.fakes import FakeD1, FakeTmdb, FakeWatchmode, show, wm_title


def count(d1, table, where="1 = 1"):
    return d1.query(f"SELECT COUNT(*) AS n FROM {table} WHERE {where}")[0]["n"]


class ResponseTest(unittest.TestCase):
    def test_rows_from_a_good_answer(self):
        payload = {"success": True, "result": [{"results": [{"n": 1}], "success": True}]}
        self.assertEqual(cloud.parse_query_response(payload), [{"n": 1}])

    def test_error_answer_raises_with_message(self):
        payload = {"success": False, "errors": [{"message": "no such table: picks"}]}
        with self.assertRaisesRegex(RuntimeError, "no such table"):
            cloud.parse_query_response(payload)

    def test_statements_are_split(self):
        self.assertEqual(cloud.statements("CREATE A; CREATE B;\n"), ["CREATE A", "CREATE B"])


class CopyTest(unittest.TestCase):
    def setUp(self):
        self.d1 = FakeD1()
        cloud.ensure_schema(self.d1)
        self.local = db.connect(":memory:")

    def test_round_trip(self):
        db.save_rating(self.local, show(1), "loved")
        cloud.copy_up(self.local, self.d1)
        fresh = db.connect(":memory:")
        cloud.copy_down(self.d1, fresh)
        self.assertEqual(db.rating_counts(fresh)["loved"], 1)

    def test_big_tables_go_up_in_chunks(self):
        titles = [{**show(n), "watchmode_id": n, "imdb_id": f"tt{n}", "service": "Netflix"} for n in range(300)]
        db.replace_service_titles(self.local, "Netflix", titles)
        cloud.copy_up(self.local, self.d1)
        self.assertEqual(count(self.d1, "catalog"), 300)

    def test_a_rating_made_during_the_job_is_kept(self):
        cloud.copy_down(self.d1, self.local)
        # Someone rates on the phone while the job is running...
        self.d1.query("INSERT INTO ratings VALUES ('me', 'tv', 42, 'loved', '2026-12-16')")
        db.save_rating(self.local, show(1), "liked")
        cloud.copy_up(self.local, self.d1)
        self.assertEqual(count(self.d1, "ratings"), 2)

    def test_a_phone_rating_is_not_overwritten(self):
        self.d1.query("INSERT INTO ratings VALUES ('me', 'tv', 1, 'bailed', '2026-12-16')")
        db.save_rating(self.local, show(1), "loved")
        cloud.copy_up(self.local, self.d1)
        self.assertEqual(count(self.d1, "ratings", "rating = 'bailed'"), 1)

    def test_job_tables_are_replaced(self):
        self.d1.query("INSERT INTO grid_queue VALUES (0, 'tv', 1, 'Old', NULL, NULL)")
        db.save_grid_queue(self.local, [show(2), show(3)])
        cloud.copy_up(self.local, self.d1)
        self.assertEqual([r["tmdb_id"] for r in self.d1.query("SELECT tmdb_id FROM grid_queue ORDER BY position")], [2, 3])


class NightlyTest(unittest.TestCase):
    def test_whole_run_fills_the_online_tables(self):
        d1 = FakeD1()
        local = db.connect(":memory:")
        watchmode = FakeWatchmode({203: [wm_title(n) for n in range(1, 6)], 26: [wm_title(9, kind="movie")]})
        recs = {s["title"]: [show(n) for n in range(1, 6)] + [show(n) for n in range(20, 40)] for s in SEED_TITLES}
        run_nightly(d1, local, watchmode, lambda imdb_id: {"rotten_tomatoes": 90, "imdb": 80}, FakeTmdb(recs),
                    log=lambda *_: None)
        self.assertEqual(count(d1, "picks", "list = 'all'"), 6)
        self.assertEqual(count(d1, "picks", "list = 'movie'"), 1)
        self.assertGreater(count(d1, "grid_queue"), 0)
        self.assertEqual(count(d1, "ratings", "rating = 'loved'"), len(SEED_TITLES))


if __name__ == "__main__":
    unittest.main()


class RealD1ErrorTest(unittest.TestCase):
    """Cloudflare answers a refused query with HTTP 400 and the reason in the body."""

    def refused(self, message):
        import io
        import json as json_module
        import urllib.error
        body = json_module.dumps({"success": False, "errors": [{"code": 7500, "message": message}]}).encode()
        return urllib.error.HTTPError("https://api.cloudflare.com/x", 400, "Bad Request", {}, io.BytesIO(body))

    def test_reason_is_read_from_the_body(self):
        from unittest import mock
        client = cloud.D1Client("account", "database", "token")
        error = self.refused("duplicate column name: keywords: SQLITE_ERROR")
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "duplicate column name"):
                client.query("ALTER TABLE title_details ADD COLUMN keywords TEXT")

    def test_migration_already_applied_on_real_d1_is_fine(self):
        from unittest import mock
        client = cloud.D1Client("account", "database", "token")

        def answer(request, timeout):
            sql = json.loads(request.data)["sql"]
            if sql.startswith("ALTER TABLE"):
                raise self.refused("duplicate column name: keywords: SQLITE_ERROR")
            import io
            return io.BytesIO(json.dumps({"success": True, "result": [{"results": []}]}).encode())

        with mock.patch("urllib.request.urlopen", side_effect=answer):
            cloud.ensure_schema(client)  # must not raise

"""The website tests use a copy of the database schema. Make sure it's current."""

import unittest
from pathlib import Path

from next_up import db

COPY = Path(__file__).resolve().parent.parent / "worker" / "test" / "schema.sql"


class SchemaCopyTest(unittest.TestCase):
    def test_copy_matches(self):
        text = COPY.read_text()
        body = text.split("\n", 1)[1]
        self.assertEqual(body, db.SCHEMA.lstrip(),
                         "worker/test/schema.sql is out of date. Regenerate it from next_up/db.py SCHEMA.")


if __name__ == "__main__":
    unittest.main()

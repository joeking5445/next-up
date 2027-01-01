"""Copy the database between Cloudflare D1 and a local SQLite file.

D1 is SQLite running on Cloudflare, so the same tables work in both places.
The nightly job copies everything down into a temporary file, runs the
same Python code as in the Codespace, then copies the results back up.

Three kinds of table:
- Tables both write to (ratings, titles) are merged when copied up: rows
  are added or updated, never deleted. A rating made on the phone while the
  nightly job is running is never lost.
- Tables only the website writes to (dismissals, watchlist) are copied down
  so the ranking can use them, and never copied up, so removing something
  from My list on the phone can't be undone by the job.
- Tables only the nightly job writes to (everything else) are replaced
  whole, so they always match tonight's results.
"""

import json
import os
import sys
import urllib.error
import urllib.request

from next_up import db

API_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database}/query"

# D1 allows at most 100 values per statement, so big tables go up in chunks.
MAX_PARAMS = 100

MERGED_TABLES = {"ratings": "INSERT OR IGNORE", "titles": "INSERT OR REPLACE"}
REPLACED_TABLES = [
    "catalog", "availability", "arrivals", "departures", "recommendation_links",
    "link_fetches", "sync_runs", "picks", "grid_queue", "title_details", "quick_filters",
    "taste_words", "one_of_a_kind",
]
WEBSITE_ONLY_TABLES = ["dismissals", "watchlist", "genre_dislikes", "rating_reasons"]
ALL_TABLES = list(MERGED_TABLES) + WEBSITE_ONLY_TABLES + REPLACED_TABLES


class D1Client:
    """Runs SQL on a D1 database through Cloudflare's API."""

    def __init__(self, account_id, database_id, api_token):
        self.url = API_URL.format(account=account_id, database=database_id)
        self.api_token = api_token
        self.requests_made = 0

    def query(self, sql, params=None):
        body = json.dumps({"sql": sql, "params": params or []}).encode()
        request = urllib.request.Request(self.url, data=body, method="POST", headers={
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        })
        self.requests_made += 1
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return parse_query_response(json.load(response))
        except urllib.error.HTTPError as error:
            # D1 answers a query it can't run with HTTP 400 and puts the reason
            # in the body. Read it, so callers see "duplicate column name"
            # rather than just "Bad Request".
            try:
                payload = json.load(error)
            except ValueError:
                raise error from None
            return parse_query_response(payload)


def parse_query_response(payload):
    """The rows from a D1 answer, or an error with D1's own message."""
    if not payload.get("success"):
        messages = "; ".join(error.get("message", "") for error in payload.get("errors", []))
        raise RuntimeError(f"D1 query failed: {messages or 'no details'}")
    results = payload.get("result") or [{}]
    return results[0].get("results") or []


def statements(schema):
    """Split a block of SQL into single statements. D1 runs one at a time."""
    return [part.strip() for part in schema.split(";") if part.strip()]


def ensure_schema(d1):
    """Create any missing tables in D1, using the same schema as the local file."""
    for statement in statements(db.SCHEMA):
        d1.query(statement)
    for change in db.MIGRATIONS:
        try:
            d1.query(change)
        except Exception as error:  # D1 and SQLite word the error differently
            if not db.already_applied(error):
                raise


def columns(conn, table):
    return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]


def chunks(rows, size):
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


def insert_rows(target_query, table, cols, rows, verb="INSERT"):
    """Insert rows using as few statements as D1's limits allow."""
    per_statement = max(1, MAX_PARAMS // len(cols))
    one_row = "(" + ", ".join("?" for _ in cols) + ")"
    for batch in chunks(rows, per_statement):
        sql = f"{verb} INTO {table} ({', '.join(cols)}) VALUES " + ", ".join(one_row for _ in batch)
        target_query(sql, [value for row in batch for value in row])


def copy_down(d1, conn):
    """Copy every table from D1 into the local file, replacing what's there."""
    for table in ALL_TABLES:
        cols = columns(conn, table)
        rows = d1.query(f"SELECT {', '.join(cols)} FROM {table}")
        conn.execute(f"DELETE FROM {table}")
        conn.executemany(
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
            [tuple(row.get(col) for col in cols) for row in rows],
        )
    conn.commit()


def copy_up(conn, d1):
    """Copy the local results up to D1: merge the website's tables, replace the rest."""
    for table in ALL_TABLES:
        if table in WEBSITE_ONLY_TABLES:
            continue
        cols = columns(conn, table)
        rows = [tuple(row) for row in conn.execute(f"SELECT {', '.join(cols)} FROM {table}")]
        if table in MERGED_TABLES:
            insert_rows(d1.query, table, cols, rows, MERGED_TABLES[table])
        else:
            d1.query(f"DELETE FROM {table}")
            insert_rows(d1.query, table, cols, rows)


def main():
    """Create any new tables in D1. The deploy workflow runs this before
    putting a new website version live, so the website never asks for a
    table that doesn't exist yet."""
    env = os.environ
    d1 = D1Client(env["CLOUDFLARE_ACCOUNT_ID"], env["D1_DATABASE_ID"], env["CLOUDFLARE_API_TOKEN"])
    ensure_schema(d1)
    print("Database tables are up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

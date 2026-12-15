"""Save titles and ratings in a SQLite database file.

SQLite is a full database that lives in a single file and comes with Python.
Cloudflare D1, where the live app will run in phase 4, uses the same engine,
so these tables can move there as they are.

Two tables:
- titles: what each title is (name, year, poster)
- ratings: who rated which title, and how
"""

import sqlite3
from datetime import datetime, timezone

from next_up.seeds import VALID_RATINGS

DEFAULT_PATH = "next_up.db"

# Titles left untapped in the grid are saved as "not seen" so they don't
# keep coming back. They don't count toward taste.
NOT_SEEN = "not_seen"
STORED_RATINGS = VALID_RATINGS | {NOT_SEEN}

# Only these ratings steer what the grid shows next.
TASTE_DRIVERS = ("loved", "liked")

SCHEMA = """
CREATE TABLE IF NOT EXISTS titles (
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    year TEXT,
    poster_url TEXT,
    PRIMARY KEY (kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS ratings (
    viewer TEXT NOT NULL,
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    rating TEXT NOT NULL,
    rated_at TEXT NOT NULL,
    PRIMARY KEY (viewer, kind, tmdb_id)
);
"""

TITLE_FIELDS = ("kind", "tmdb_id", "title", "year", "poster_url")


def connect(path=DEFAULT_PATH):
    """Open the database file, creating the tables the first time."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save_title(conn, title):
    conn.execute(
        """INSERT INTO titles (kind, tmdb_id, title, year, poster_url)
           VALUES (:kind, :tmdb_id, :title, :year, :poster_url)
           ON CONFLICT (kind, tmdb_id) DO UPDATE SET
               title = excluded.title, year = excluded.year, poster_url = excluded.poster_url""",
        {field: title.get(field) for field in TITLE_FIELDS},
    )


def save_rating(conn, title, rating, viewer="me", replace=True):
    """Save one rating. replace=False keeps an existing rating untouched."""
    if rating not in STORED_RATINGS:
        raise ValueError(f"Unknown rating: {rating}")
    save_title(conn, title)
    # A seed should never overwrite a rating you changed in the app later.
    verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
    conn.execute(
        f"{verb} INTO ratings (viewer, kind, tmdb_id, rating, rated_at) VALUES (?, ?, ?, ?, ?)",
        (viewer, title["kind"], title["tmdb_id"], rating, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


def rated_keys(conn, viewer="me"):
    """Every title this viewer has already answered, including not seen."""
    rows = conn.execute("SELECT kind, tmdb_id FROM ratings WHERE viewer = ?", (viewer,))
    return {(row["kind"], row["tmdb_id"]) for row in rows}


def taste_titles(conn, viewer="me", limit=None):
    """Loved titles first, then liked, newest first within each."""
    sql = """SELECT t.kind, t.tmdb_id, t.title, t.year, t.poster_url, r.rating
             FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
             WHERE r.viewer = ? AND r.rating IN (?, ?)
             ORDER BY r.rating = 'loved' DESC, r.rated_at DESC"""
    params = [viewer, *TASTE_DRIVERS]
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    return [dict(row) for row in conn.execute(sql, params)]


def rating_counts(conn, viewer="me"):
    counts = {rating: 0 for rating in ("loved", "liked", "meh", "bailed", NOT_SEEN)}
    rows = conn.execute(
        "SELECT rating, COUNT(*) AS n FROM ratings WHERE viewer = ? GROUP BY rating", (viewer,)
    )
    for row in rows:
        counts[row["rating"]] = row["n"]
    return counts

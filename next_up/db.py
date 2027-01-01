"""Save titles and ratings in a SQLite database file.

SQLite is a full database that lives in a single file and comes with Python.
Cloudflare D1, where the live app will run in phase 4, uses the same engine,
so these tables can move there as they are.

Taste tables (phase 2):
- titles: what each title is (name, year, poster)
- ratings: who rated which title, and how

Catalog tables (phase 3), refreshed by the sync:
- catalog: popular titles on your services, with their scores
- availability: which of your services has each title
- arrivals: new and upcoming releases on your services
- departures: titles that may leave your services soon

Picks tables (phase 4a):
- recommendation_links: TMDB's "people who liked X also liked Y", saved
  for each title you loved or liked, so picks don't have to ask every time
- link_fetches: when each title's links were last fetched

Online tables (phase 4b), filled by the nightly job for the website:
- picks: ranked picks, saved as three lists (all, tv, movie)
- grid_queue: the next tap-grid titles

Your choices on picks (phase 5a), written by the website:
- dismissals: picks you said no to, and why ("not interested" is for good,
  "not tonight" hides a pick for a week)
- watchlist: titles you saved to My list
- genre_dislikes: genres you turned down with "Not my genre"
- rating_reasons: what you said you liked about a title, such as "heist"

Details (phase 5b), filled by the nightly job:
- title_details: description, genres, trailer, IMDb id, length and
  keywords, looked up once per title on TMDB
- quick_filters: the filter chips, copied from config.py each night
- taste_words: the genres and keywords you can give as a reason, with how
  many titles on your services have each one
- one_of_a_kind: titles unlike anything else, and what makes each one special

Every table uses the same (kind, tmdb_id) pair to name a title, which is
what lets phase 4 match your ratings to what's streaming.
"""

import sqlite3
from datetime import datetime, timedelta, timezone

from next_up.config import AWARDS_RECHECK_DAYS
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
CREATE TABLE IF NOT EXISTS catalog (
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    watchmode_id INTEGER,
    imdb_id TEXT,
    title TEXT NOT NULL,
    year TEXT,
    imdb_score INTEGER,
    rt_score INTEGER,
    metacritic_score INTEGER,
    scores_checked_at TEXT,
    rt_audience_score INTEGER,
    rt_checked_at TEXT,
    awards TEXT,
    awards_checked_at TEXT,
    PRIMARY KEY (kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS availability (
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    service TEXT NOT NULL,
    PRIMARY KEY (kind, tmdb_id, service)
);
CREATE TABLE IF NOT EXISTS arrivals (
    title TEXT NOT NULL,
    kind TEXT,
    tmdb_id INTEGER,
    season INTEGER,
    service TEXT NOT NULL,
    release_date TEXT,
    poster_url TEXT
);
CREATE TABLE IF NOT EXISTS departures (
    title TEXT NOT NULL,
    season INTEGER,
    service TEXT NOT NULL,
    leaving_date TEXT
);
CREATE TABLE IF NOT EXISTS recommendation_links (
    from_kind TEXT NOT NULL,
    from_tmdb_id INTEGER NOT NULL,
    to_kind TEXT NOT NULL,
    to_tmdb_id INTEGER NOT NULL,
    PRIMARY KEY (from_kind, from_tmdb_id, to_kind, to_tmdb_id)
);
CREATE TABLE IF NOT EXISTS link_fetches (
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS picks (
    list TEXT NOT NULL,
    position INTEGER NOT NULL,
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    year TEXT,
    poster_url TEXT,
    services TEXT,
    reason TEXT,
    scores TEXT,
    score INTEGER,
    PRIMARY KEY (list, position)
);
CREATE TABLE IF NOT EXISTS grid_queue (
    position INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    year TEXT,
    poster_url TEXT
);
CREATE TABLE IF NOT EXISTS dismissals (
    viewer TEXT NOT NULL,
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    hidden_until TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (viewer, kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS watchlist (
    viewer TEXT NOT NULL,
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (viewer, kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS title_details (
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    overview TEXT,
    genres TEXT,
    imdb_id TEXT,
    trailer_key TEXT,
    length TEXT,
    keywords TEXT,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS genre_dislikes (
    viewer TEXT NOT NULL,
    genre TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (viewer, genre)
);
CREATE TABLE IF NOT EXISTS quick_filters (
    key TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rating_reasons (
    viewer TEXT NOT NULL,
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    feature TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (viewer, kind, tmdb_id, feature)
);
CREATE TABLE IF NOT EXISTS taste_words (
    feature TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    titles INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS one_of_a_kind (
    kind TEXT NOT NULL,
    tmdb_id INTEGER NOT NULL,
    style TEXT NOT NULL,
    style_position INTEGER NOT NULL,
    why TEXT NOT NULL,
    PRIMARY KEY (kind, tmdb_id)
);
CREATE TABLE IF NOT EXISTS sync_runs (
    finished_at TEXT NOT NULL,
    watchmode_requests INTEGER NOT NULL,
    scores_looked_up INTEGER NOT NULL
);
"""

TITLE_FIELDS = ("kind", "tmdb_id", "title", "year", "poster_url")

# Changes to tables that already exist. CREATE TABLE IF NOT EXISTS can't add
# a column to an existing table, so each change runs once here; running it
# again is harmless.
MIGRATIONS = [
    "ALTER TABLE title_details ADD COLUMN keywords TEXT",
    "ALTER TABLE catalog ADD COLUMN rt_audience_score INTEGER",
    "ALTER TABLE catalog ADD COLUMN rt_checked_at TEXT",
    "ALTER TABLE catalog ADD COLUMN awards TEXT",
    "ALTER TABLE catalog ADD COLUMN awards_checked_at TEXT",
]


def already_applied(error):
    return "duplicate column" in str(error).lower()


def connect(path=DEFAULT_PATH):
    """Open the database file, creating the tables the first time."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    for change in MIGRATIONS:
        try:
            conn.execute(change)
        except sqlite3.OperationalError as error:
            if not already_applied(error):
                raise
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
    if rating != NOT_SEEN:
        # Watched it, so it comes off My list.
        conn.execute("DELETE FROM watchlist WHERE viewer = ? AND kind = ? AND tmdb_id = ?",
                     (viewer, title["kind"], title["tmdb_id"]))
    conn.commit()


def rated_keys(conn, viewer="me", include_not_seen=True):
    """Every title this viewer has already answered.

    The tap grid skips "not seen" titles too, so they don't come back. The
    picks screen keeps them, because an unseen title is a fine pick.
    """
    sql = "SELECT kind, tmdb_id FROM ratings WHERE viewer = ?"
    if not include_not_seen:
        sql += f" AND rating != '{NOT_SEEN}'"
    return {(row["kind"], row["tmdb_id"]) for row in conn.execute(sql, (viewer,))}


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


# Catalog (phase 3) ---------------------------------------------------------


def now():
    return datetime.now(timezone.utc).isoformat()


def save_catalog_title(conn, title):
    """Add or refresh a catalog title. Keeps any scores already found."""
    conn.execute(
        """INSERT INTO catalog (kind, tmdb_id, watchmode_id, imdb_id, title, year)
           VALUES (:kind, :tmdb_id, :watchmode_id, :imdb_id, :title, :year)
           ON CONFLICT (kind, tmdb_id) DO UPDATE SET
               watchmode_id = excluded.watchmode_id,
               imdb_id = COALESCE(excluded.imdb_id, catalog.imdb_id),
               title = excluded.title, year = excluded.year""",
        {field: title.get(field) for field in ("kind", "tmdb_id", "watchmode_id", "imdb_id", "title", "year")},
    )


def replace_service_titles(conn, service, titles):
    """Swap in this sync's titles for one service, dropping last sync's list."""
    conn.execute("DELETE FROM availability WHERE service = ?", (service,))
    for title in titles:
        save_catalog_title(conn, title)
        conn.execute(
            "INSERT OR IGNORE INTO availability (kind, tmdb_id, service) VALUES (?, ?, ?)",
            (title["kind"], title["tmdb_id"], service),
        )
    conn.commit()


def add_to_services(conn, title, services):
    """Add a title to services the sync found it missing from, such as one that
    isn't popular enough for Watchmode's list."""
    save_title(conn, title)
    conn.execute(
        """INSERT INTO catalog (kind, tmdb_id, imdb_id, title, year) VALUES (:kind, :tmdb_id, :imdb_id, :title, :year)
           ON CONFLICT (kind, tmdb_id) DO UPDATE SET imdb_id = COALESCE(catalog.imdb_id, excluded.imdb_id)""",
        {field: title.get(field) for field in ("kind", "tmdb_id", "imdb_id", "title", "year")},
    )
    conn.executemany("INSERT OR IGNORE INTO availability (kind, tmdb_id, service) VALUES (?, ?, ?)",
                     [(title["kind"], title["tmdb_id"], service) for service in services])
    conn.commit()


def on_services(conn, kind, tmdb_id):
    return conn.execute("SELECT 1 FROM availability WHERE kind = ? AND tmdb_id = ?", (kind, tmdb_id)).fetchone() is not None


def drop_services_not_in(conn, services):
    """Forget availability for a service you removed from MY_SERVICES."""
    marks = ",".join("?" for _ in services)
    conn.execute(f"DELETE FROM availability WHERE service NOT IN ({marks})", list(services))
    conn.commit()


def replace_arrivals(conn, arrivals):
    conn.execute("DELETE FROM arrivals")
    conn.executemany(
        """INSERT INTO arrivals (title, kind, tmdb_id, season, service, release_date, poster_url)
           VALUES (:title, :kind, :tmdb_id, :season, :service, :release_date, :poster_url)""",
        arrivals,
    )
    conn.commit()


def replace_departures(conn, departures):
    conn.execute("DELETE FROM departures")
    conn.executemany(
        "INSERT INTO departures (title, season, service, leaving_date) VALUES (:title, :season, :service, :leaving_date)",
        departures,
    )
    conn.commit()


def titles_needing_scores(conn, limit, recheck_days=AWARDS_RECHECK_DAYS):
    """Titles whose scores and awards were never looked up on OMDb, or not lately.

    Titles with no scores yet go first, then the ones in your picks and on
    My list, because those are the ones you see.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(days=recheck_days)).isoformat()
    rows = conn.execute(
        """SELECT c.kind, c.tmdb_id, c.imdb_id, c.title FROM catalog c
           WHERE c.imdb_id IS NOT NULL AND (c.awards_checked_at IS NULL OR c.awards_checked_at < ?)
             AND (EXISTS (SELECT 1 FROM availability a WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id)
                  OR EXISTS (SELECT 1 FROM watchlist w WHERE w.kind = c.kind AND w.tmdb_id = c.tmdb_id))
           ORDER BY c.scores_checked_at IS NOT NULL,
                    NOT EXISTS (SELECT 1 FROM picks p WHERE p.kind = c.kind AND p.tmdb_id = c.tmdb_id)
                    AND NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.kind = c.kind AND w.tmdb_id = c.tmdb_id),
                    c.awards_checked_at, c.tmdb_id
           LIMIT ?""",
        (cutoff, limit),
    )
    return [dict(row) for row in rows]


def save_scores(conn, kind, tmdb_id, scores):
    """Save OMDb's scores, as numbers from 0 to 100, and its awards summary.

    Something missing this time never erases what an earlier check found. A
    critic score already there is kept, because MDBList's is the fresher one.
    """
    checked = now()
    conn.execute(
        """UPDATE catalog SET imdb_score = COALESCE(?, imdb_score), rt_score = COALESCE(rt_score, ?),
                  metacritic_score = COALESCE(?, metacritic_score), awards = COALESCE(?, awards),
                  scores_checked_at = ?, awards_checked_at = ?
           WHERE kind = ? AND tmdb_id = ?""",
        (scores.get("imdb"), scores.get("rotten_tomatoes"), scores.get("metacritic"), scores.get("awards"),
         checked, checked, kind, tmdb_id),
    )
    conn.commit()


def titles_needing_rt(conn, limit, recheck_days):
    """Titles whose Rotten Tomatoes scores were never checked, or not lately.

    Never-checked titles go first, and among those, the ones in your picks
    and on My list, because those are the ones you see.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(days=recheck_days)).isoformat()
    rows = conn.execute(
        """SELECT c.kind, c.tmdb_id FROM catalog c
           WHERE (c.rt_checked_at IS NULL OR c.rt_checked_at < ?)
             AND (EXISTS (SELECT 1 FROM availability a WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id)
                  OR EXISTS (SELECT 1 FROM watchlist w WHERE w.kind = c.kind AND w.tmdb_id = c.tmdb_id))
           ORDER BY c.rt_checked_at IS NOT NULL,
                    NOT EXISTS (SELECT 1 FROM picks p WHERE p.kind = c.kind AND p.tmdb_id = c.tmdb_id)
                    AND NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.kind = c.kind AND w.tmdb_id = c.tmdb_id),
                    c.rt_checked_at, c.tmdb_id
           LIMIT ?""",
        (cutoff, limit),
    )
    return [dict(row) for row in rows]


def save_rt_scores(conn, kind, tmdb_id, scores):
    """Save both Rotten Tomatoes scores. A missing one never erases a score already found."""
    conn.execute(
        """UPDATE catalog SET rt_score = COALESCE(?, rt_score),
                  rt_audience_score = COALESCE(?, rt_audience_score), rt_checked_at = ?
           WHERE kind = ? AND tmdb_id = ?""",
        (scores.get("critics"), scores.get("audience"), now(), kind, tmdb_id),
    )
    conn.commit()


def record_sync(conn, watchmode_requests, scores_looked_up):
    conn.execute(
        "INSERT INTO sync_runs (finished_at, watchmode_requests, scores_looked_up) VALUES (?, ?, ?)",
        (now(), watchmode_requests, scores_looked_up),
    )
    conn.commit()


def catalog_summary(conn):
    """Counts per service, for the end-of-sync report."""
    rows = conn.execute(
        """SELECT a.service, COUNT(*) AS titles,
                  SUM(c.rt_score IS NOT NULL) AS with_rt,
                  SUM(c.rt_audience_score IS NOT NULL) AS with_audience,
                  SUM(c.scores_checked_at IS NOT NULL) AS checked
           FROM availability a JOIN catalog c ON c.kind = a.kind AND c.tmdb_id = a.tmdb_id
           GROUP BY a.service ORDER BY a.service"""
    )
    return [dict(row) for row in rows]


# Picks (phase 4a) -----------------------------------------------------------


def links_fetched_at(conn, title):
    row = conn.execute(
        "SELECT fetched_at FROM link_fetches WHERE kind = ? AND tmdb_id = ?", (title["kind"], title["tmdb_id"])
    ).fetchone()
    return row["fetched_at"] if row else None


def save_links(conn, title, recommendations):
    """Replace one title's saved recommendations with a fresh list."""
    conn.execute(
        "DELETE FROM recommendation_links WHERE from_kind = ? AND from_tmdb_id = ?", (title["kind"], title["tmdb_id"])
    )
    for rec in recommendations:
        # Saving the recommended title too gives the picks screen its poster.
        save_title(conn, rec)
        conn.execute(
            "INSERT OR IGNORE INTO recommendation_links VALUES (?, ?, ?, ?)",
            (title["kind"], title["tmdb_id"], rec["kind"], rec["tmdb_id"]),
        )
    conn.execute(
        "INSERT OR REPLACE INTO link_fetches (kind, tmdb_id, fetched_at) VALUES (?, ?, ?)",
        (title["kind"], title["tmdb_id"], now()),
    )
    conn.commit()


def links_for(conn, viewer="me"):
    """For each recommended title, which of your loved or liked titles point to it.

    Returns {(kind, tmdb_id): [{"title": ..., "rating": ...}, ...]}.
    """
    rows = conn.execute(
        """SELECT l.to_kind, l.to_tmdb_id, l.from_kind, l.from_tmdb_id, t.title, r.rating
           FROM recommendation_links l
           JOIN ratings r ON r.kind = l.from_kind AND r.tmdb_id = l.from_tmdb_id
           JOIN titles t ON t.kind = l.from_kind AND t.tmdb_id = l.from_tmdb_id
           WHERE r.viewer = ? AND r.rating IN (?, ?)""",
        (viewer, *TASTE_DRIVERS),
    )
    links = {}
    for row in rows:
        links.setdefault((row["to_kind"], row["to_tmdb_id"]), []).append(
            {"title": row["title"], "rating": row["rating"], "from": (row["from_kind"], row["from_tmdb_id"])}
        )
    return links


def catalog_with_services(conn):
    """Every title on your services, with its scores, services and poster."""
    rows = conn.execute(
        """SELECT c.kind, c.tmdb_id, c.title, c.year, c.imdb_score, c.rt_score, c.rt_audience_score,
                  c.rt_checked_at, c.metacritic_score, c.awards,
                  GROUP_CONCAT(a.service, ', ') AS services, t.poster_url
           FROM catalog c
           JOIN availability a ON a.kind = c.kind AND a.tmdb_id = c.tmdb_id
           LEFT JOIN titles t ON t.kind = c.kind AND t.tmdb_id = c.tmdb_id
           GROUP BY c.kind, c.tmdb_id"""
    )
    return [dict(row) for row in rows]


# Online (phase 4b) ----------------------------------------------------------

PICK_FIELDS = ("kind", "tmdb_id", "title", "year", "poster_url", "services", "reason", "scores", "score")


def save_pick_list(conn, list_name, picks):
    """Replace one saved list of picks ("all", "tv" or "movie")."""
    conn.execute("DELETE FROM picks WHERE list = ?", (list_name,))
    conn.executemany(
        f"INSERT INTO picks (list, position, {', '.join(PICK_FIELDS)}) VALUES (?, ?, {', '.join('?' for _ in PICK_FIELDS)})",
        [(list_name, position, *(pick.get(field) for field in PICK_FIELDS)) for position, pick in enumerate(picks)],
    )
    conn.commit()


def save_grid_queue(conn, titles):
    conn.execute("DELETE FROM grid_queue")
    conn.executemany(
        "INSERT INTO grid_queue (position, kind, tmdb_id, title, year, poster_url) VALUES (?, ?, ?, ?, ?, ?)",
        [(n, t["kind"], t["tmdb_id"], t["title"], t.get("year"), t.get("poster_url")) for n, t in enumerate(titles)],
    )
    conn.commit()


def save_one_of_a_kind(conn, titles):
    conn.execute("DELETE FROM one_of_a_kind")
    conn.executemany(
        """INSERT OR IGNORE INTO one_of_a_kind (kind, tmdb_id, style, style_position, why)
           VALUES (:kind, :tmdb_id, :style, :style_position, :why)""", titles)
    conn.commit()


def one_of_a_kind(conn):
    """{(kind, tmdb_id): {"style": ..., "why": ...}} for the ones on your services."""
    return {(row["kind"], row["tmdb_id"]): {"style": row["style"], "style_position": row["style_position"], "why": row["why"]}
            for row in conn.execute("SELECT * FROM one_of_a_kind")}


# Dismissals and My list (phase 5a) ------------------------------------------

DISMISS_REASONS = {"not_interested": None, "not_tonight": 7, "not_my_genre": None}  # days hidden; None means for good


def dismiss(conn, title, reason, viewer="me", genres=()):
    """Hide a pick. "Not my genre" also turns down the genres you picked.

    Returns only the genres that weren't turned down already, so Undo knows
    which ones to take back.
    """
    if reason not in DISMISS_REASONS:
        raise ValueError(f"Unknown reason: {reason}")
    if reason == "not_my_genre" and not genres:
        raise ValueError("Pick at least one genre")
    already = disliked_genres(conn, viewer)
    for genre in genres:
        conn.execute("INSERT OR IGNORE INTO genre_dislikes (viewer, genre, created_at) VALUES (?, ?, ?)",
                     (viewer, genre, now()))
    days = DISMISS_REASONS[reason]
    until = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat() if days else None
    save_title(conn, title)
    conn.execute(
        "INSERT OR REPLACE INTO dismissals (viewer, kind, tmdb_id, reason, hidden_until, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (viewer, title["kind"], title["tmdb_id"], reason, until, now()),
    )
    conn.commit()
    return [genre for genre in genres if genre not in already]


def undo_dismissal(conn, kind, tmdb_id, viewer="me", genres=()):
    """Bring a title back, and take back the genres that dismissal added."""
    conn.execute("DELETE FROM dismissals WHERE viewer = ? AND kind = ? AND tmdb_id = ?", (viewer, kind, tmdb_id))
    conn.executemany("DELETE FROM genre_dislikes WHERE viewer = ? AND genre = ?", [(viewer, g) for g in genres])
    conn.commit()


def add_to_watchlist(conn, title, viewer="me"):
    save_title(conn, title)
    conn.execute(
        "INSERT OR IGNORE INTO watchlist (viewer, kind, tmdb_id, added_at) VALUES (?, ?, ?, ?)",
        (viewer, title["kind"], title["tmdb_id"], now()),
    )
    conn.commit()


def remove_from_watchlist(conn, kind, tmdb_id, viewer="me"):
    conn.execute("DELETE FROM watchlist WHERE viewer = ? AND kind = ? AND tmdb_id = ?", (viewer, kind, tmdb_id))
    conn.commit()


def hidden_keys(conn, viewer="me"):
    """Titles to keep off the picks: dismissed (and still hidden) or on My list."""
    rows = conn.execute(
        """SELECT kind, tmdb_id FROM dismissals
           WHERE viewer = ? AND (hidden_until IS NULL OR hidden_until > ?)
           UNION SELECT kind, tmdb_id FROM watchlist WHERE viewer = ?""",
        (viewer, now(), viewer),
    )
    return {(row["kind"], row["tmdb_id"]) for row in rows}


def watchlist_items(conn, viewer="me"):
    """My list, newest first, with where each title streams and whether it may leave."""
    rows = conn.execute(
        """SELECT w.kind, w.tmdb_id, t.title, t.year, t.poster_url,
                  c.kind IS NOT NULL AS in_catalog, c.imdb_score, c.rt_score, c.rt_audience_score,
                  c.rt_checked_at, c.metacritic_score, c.awards,
                  (SELECT GROUP_CONCAT(a.service, ', ') FROM availability a
                   WHERE a.kind = w.kind AND a.tmdb_id = w.tmdb_id) AS services,
                  (SELECT MIN(d.leaving_date) FROM departures d
                   WHERE LOWER(d.title) = LOWER(t.title)) AS leaving_date
           FROM watchlist w JOIN titles t ON t.kind = w.kind AND t.tmdb_id = w.tmdb_id
           LEFT JOIN catalog c ON c.kind = w.kind AND c.tmdb_id = w.tmdb_id
           WHERE w.viewer = ? ORDER BY w.added_at DESC""",
        (viewer,),
    )
    return [dict(row) for row in rows]


# Details and genres (phase 5b) ----------------------------------------------

DETAIL_FIELDS = ("overview", "genres", "imdb_id", "trailer_key", "length", "keywords")


def details_for(conn, keys):
    """Saved details for these titles, as {(kind, tmdb_id): {...}}."""
    found = {}
    for kind, tmdb_id in keys:
        row = conn.execute(
            f"SELECT {', '.join(DETAIL_FIELDS)} FROM title_details WHERE kind = ? AND tmdb_id = ?", (kind, tmdb_id)
        ).fetchone()
        if row:
            found[(kind, tmdb_id)] = dict(row)
    return found


def save_details(conn, details):
    conn.execute(
        f"""INSERT OR REPLACE INTO title_details (kind, tmdb_id, {', '.join(DETAIL_FIELDS)}, fetched_at)
            VALUES (?, ?, {', '.join('?' for _ in DETAIL_FIELDS)}, ?)""",
        (details["kind"], details["tmdb_id"], *(details.get(f) for f in DETAIL_FIELDS), now()),
    )
    save_title(conn, details)
    conn.commit()


def disliked_genres(conn, viewer="me"):
    return {row["genre"] for row in conn.execute("SELECT genre FROM genre_dislikes WHERE viewer = ?", (viewer,))}


def undo_genre(conn, genre, viewer="me"):
    conn.execute("DELETE FROM genre_dislikes WHERE viewer = ? AND genre = ?", (viewer, genre))
    conn.commit()


def save_filters(conn, chips):
    conn.execute("DELETE FROM quick_filters")
    conn.executemany("INSERT INTO quick_filters (key, label, position) VALUES (?, ?, ?)",
                     [(chip["key"], chip["label"], n) for n, chip in enumerate(chips)])
    conn.commit()


# Taste profile (phase 7a) ---------------------------------------------------


def rated_titles(conn, viewer="me"):
    """Every title you've rated (not "not seen"), with its rating and your reasons."""
    reasons = {}
    for row in conn.execute("SELECT kind, tmdb_id, feature FROM rating_reasons WHERE viewer = ?", (viewer,)):
        reasons.setdefault((row["kind"], row["tmdb_id"]), []).append(row["feature"])
    rows = conn.execute(
        """SELECT t.kind, t.tmdb_id, t.title, t.year, t.poster_url, r.rating
           FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
           WHERE r.viewer = ? AND r.rating IN ('loved', 'liked', 'meh', 'bailed')""",
        (viewer,),
    )
    return [{**row, "reasons": reasons.get((row["kind"], row["tmdb_id"]), [])} for row in rows]


def save_taste_words(conn, words):
    conn.execute("DELETE FROM taste_words")
    conn.executemany("INSERT INTO taste_words (feature, label, titles) VALUES (:feature, :label, :titles)", words)
    conn.commit()

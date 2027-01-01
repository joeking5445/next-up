-- Copy of SCHEMA in next_up/db.py, for the website tests. tests/test_schema_copy.py checks they match.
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

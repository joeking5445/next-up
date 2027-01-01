"""A stand-in for TmdbClient so tests never touch the internet."""


class FakeTmdb:
    def __init__(self, recommendations=None, genres=None, keywords=None):
        # recommendations: {title name: [title dicts]}; genres and keywords: {tmdb_id: "a, b"}
        self.recs = recommendations or {}
        self.genres = genres or {}
        self.keywords = keywords or {}
        self.ids = {}

    def find(self, title, kind, year=None):
        # Give each name a stable made-up id.
        tmdb_id = self.ids.setdefault(title, 1000 + len(self.ids))
        return {"kind": kind, "tmdb_id": tmdb_id, "title": title, "year": str(year) if year else None, "poster_url": None}

    def search(self, title, kind, year):
        # Nothing to find unless a test fills in self.found: {name: [titles]}
        return getattr(self, "found", {}).get(title, [])

    def providers(self, kind, tmdb_id):
        return getattr(self, "provider_ids", {}).get(tmdb_id, [])

    def recommendations(self, title):
        self.rec_calls = getattr(self, "rec_calls", 0) + 1
        return self.recs.get(title["title"], [])

    def details(self, kind, tmdb_id):
        self.detail_calls = getattr(self, "detail_calls", 0) + 1
        return {"kind": kind, "tmdb_id": tmdb_id, "title": f"Title {tmdb_id}", "year": None,
                "poster_url": f"https://image.example/{tmdb_id}.jpg",
                "overview": f"About title {tmdb_id}.", "genres": self.genres.get(tmdb_id, "Drama"),
                "imdb_id": f"tt{tmdb_id:07d}", "trailer_key": f"key{tmdb_id}", "length": "1 season",
                "keywords": self.keywords.get(tmdb_id, "")}


def show(tmdb_id, name=None, kind="tv"):
    return {"kind": kind, "tmdb_id": tmdb_id, "title": name or f"Show {tmdb_id}", "year": "2020", "poster_url": None}


class FakeWatchmode:
    """Stand-in for WatchmodeClient. Answers come from plain dictionaries."""

    def __init__(self, titles_by_service=None, releases=None, leaving=None):
        self.titles_by_service = titles_by_service or {}
        self._releases = releases or []
        self._leaving = leaving or []
        self.requests_made = 0

    def list_titles(self, source_id, region, limit):
        self.requests_made += 1
        return {"titles": self.titles_by_service.get(source_id, [])[:limit]}

    def releases(self):
        self.requests_made += 1
        return {"releases": self._releases}

    def leaving(self, region):
        self.requests_made += 1
        return {"leaving_dates": self._leaving}


def wm_title(n, kind="tv", imdb=True):
    """One title the way Watchmode's list-titles sends it."""
    return {"id": 5000 + n, "title": f"Title {n}", "year": 2020, "imdb_id": f"tt{n:07d}" if imdb else None,
            "tmdb_id": n, "tmdb_type": kind, "type": "tv_series" if kind == "tv" else "movie"}


class FakeD1:
    """Stand-in for D1Client: a real SQLite database in memory, which is what
    D1 is underneath. It also checks D1's limit of 100 values per statement."""

    def __init__(self):
        import sqlite3
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.requests_made = 0

    def query(self, sql, params=None):
        params = params or []
        if len(params) > 100:
            raise AssertionError(f"{len(params)} values in one statement; D1 allows 100")
        self.requests_made += 1
        rows = [dict(row) for row in self.conn.execute(sql, params)]
        self.conn.commit()
        return rows

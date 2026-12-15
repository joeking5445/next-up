"""A stand-in for TmdbClient so tests never touch the internet."""


class FakeTmdb:
    def __init__(self, recommendations=None):
        # recommendations: {title name: [title dicts]}
        self.recs = recommendations or {}
        self.ids = {}

    def find(self, title, kind, year=None):
        # Give each name a stable made-up id.
        tmdb_id = self.ids.setdefault(title, 1000 + len(self.ids))
        return {"kind": kind, "tmdb_id": tmdb_id, "title": title, "year": str(year) if year else None, "poster_url": None}

    def recommendations(self, title):
        return self.recs.get(title["title"], [])


def show(tmdb_id, name=None, kind="tv"):
    return {"kind": kind, "tmdb_id": tmdb_id, "title": name or f"Show {tmdb_id}", "year": "2020", "poster_url": None}

"""Talk to TMDB, a free movie and TV database.

Phase 2 uses it for two things: finding a title's TMDB id, and getting the
titles TMDB recommends to people who liked it.

Like omdb.py, the internet calls (TmdbClient) are kept apart from the code
that reads TMDB's answers (parse_results), so tests can check the reading
part without a key.
"""

import json
import urllib.parse
import urllib.request

API_URL = "https://api.themoviedb.org/3"
POSTER_URL = "https://image.tmdb.org/t/p/w342"

# The seed file says "series"; TMDB says "tv".
KIND_FOR_TYPE = {"series": "tv", "movie": "movie"}


def parse_results(payload, kind):
    """Turn a TMDB list answer into simple title dictionaries."""
    titles = []
    for item in payload.get("results", []):
        # TV and movies use different field names for the same idea.
        if kind == "tv":
            name, date = item.get("name"), item.get("first_air_date")
        else:
            name, date = item.get("title"), item.get("release_date")
        if not name or not item.get("id"):
            continue
        poster = item.get("poster_path")
        titles.append({
            "kind": kind,
            "tmdb_id": item["id"],
            "title": name,
            "year": (date or "")[:4] or None,
            "poster_url": f"{POSTER_URL}{poster}" if poster else None,
        })
    return titles


class TmdbClient:
    """Makes the actual calls to TMDB. Tests swap in a fake one."""

    def __init__(self, api_key):
        self.api_key = api_key

    def _get(self, path, **params):
        params["api_key"] = self.api_key
        url = f"{API_URL}{path}?{urllib.parse.urlencode(params)}"
        with urllib.request.urlopen(url, timeout=10) as response:
            return json.load(response)

    def find(self, title, kind, year=None):
        """Return TMDB's best match for a title, or None."""
        if year:
            year_param = "first_air_date_year" if kind == "tv" else "year"
            found = parse_results(self._get(f"/search/{kind}", query=title, **{year_param: year}), kind)
            if found:
                return found[0]
        # No year, or the year didn't match anything: search by name alone.
        found = parse_results(self._get(f"/search/{kind}", query=title), kind)
        return found[0] if found else None

    def recommendations(self, title):
        """Titles TMDB recommends to people who liked this one."""
        payload = self._get(f"/{title['kind']}/{title['tmdb_id']}/recommendations")
        return parse_results(payload, title["kind"])

    def details(self, kind, tmdb_id):
        """One title's basic details, used to fill in a missing poster."""
        found = parse_results({"results": [self._get(f"/{kind}/{tmdb_id}")]}, kind)
        return found[0] if found else None

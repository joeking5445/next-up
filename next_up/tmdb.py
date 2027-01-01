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

from next_up.config import REGION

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


def parse_details(payload, kind):
    """The parts of a TMDB details answer the app shows, or None if it's empty."""
    found = parse_results({"results": [payload]}, kind)
    if not found:
        return None
    title = found[0]
    videos = (payload.get("videos") or {}).get("results", [])
    trailers = [v for v in videos if v.get("site") == "YouTube" and v.get("type") == "Trailer" and v.get("key")]
    # Prefer the studio's official trailer when there is one.
    trailers.sort(key=lambda v: not v.get("official"))
    imdb_id = payload.get("imdb_id") or (payload.get("external_ids") or {}).get("imdb_id")
    title.update({
        "overview": (payload.get("overview") or "").strip() or None,
        "genres": ", ".join(g["name"] for g in payload.get("genres", []) if g.get("name")) or None,
        "imdb_id": imdb_id or None,
        "trailer_key": trailers[0]["key"] if trailers else None,
        "length": length_label(payload, kind),
        # Shows list keywords under "results", movies under "keywords".
        # An empty string means "looked up, none found".
        "keywords": ", ".join(k["name"] for k in keyword_items(payload) if k.get("name")),
    })
    return title


def keyword_items(payload):
    found = payload.get("keywords") or {}
    return found.get("results") or found.get("keywords") or []


def length_label(payload, kind):
    """ "2h 7m" for a movie, "4 seasons" for a show."""
    if kind == "movie":
        minutes = payload.get("runtime") or 0
        if not minutes:
            return None
        return f"{minutes // 60}h {minutes % 60}m" if minutes >= 60 else f"{minutes}m"
    seasons = payload.get("number_of_seasons") or 0
    if not seasons:
        return None
    return f"{seasons} season" + ("s" if seasons > 1 else "")


def parse_providers(payload, region):
    """Services where a title is included in the plan. Renting and buying don't count."""
    found = (payload.get("results") or {}).get(region) or {}
    return [p["provider_id"] for way in ("flatrate", "ads") for p in found.get(way, [])]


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

    def search(self, title, kind, year):
        """Every TMDB result for a name, those from that year first."""
        year_param = "first_air_date_year" if kind == "tv" else "year"
        return (parse_results(self._get(f"/search/{kind}", query=title, **{year_param: year}), kind)
                + parse_results(self._get(f"/search/{kind}", query=title), kind))

    def providers(self, kind, tmdb_id, region=REGION):
        """TMDB's ids for the services that stream a title (its data is from JustWatch)."""
        return parse_providers(self._get(f"/{kind}/{tmdb_id}/watch/providers"), region)

    def recommendations(self, title):
        """Titles TMDB recommends to people who liked this one."""
        payload = self._get(f"/{title['kind']}/{title['tmdb_id']}/recommendations")
        return parse_results(payload, title["kind"])

    def details(self, kind, tmdb_id):
        """One title's full details: description, genres, trailer, IMDb id, length."""
        payload = self._get(f"/{kind}/{tmdb_id}", append_to_response="videos,external_ids,keywords")
        return parse_details(payload, kind)

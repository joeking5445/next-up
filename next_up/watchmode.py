"""Talk to Watchmode, which knows what's streaming on each service.

Three questions this app asks it:
- What's popular on this service right now? (list_titles)
- What's new, or coming soon? (releases)
- What may be leaving soon? (leaving)

As in omdb.py and tmdb.py, the internet calls (WatchmodeClient) are kept
apart from the code that reads the answers (the parse_ functions), so tests
can check the reading part without a key.

Watchmode's free plan allows 2,500 requests a month, and each call here
costs 1. A full sync uses about 7.
"""

import json
import urllib.parse
import urllib.request
from datetime import date, timedelta

API_URL = "https://api.watchmode.com/v1"


def tmdb_kind(item):
    """TMDB's word for the title: "tv" or "movie"."""
    if item.get("tmdb_type") in ("tv", "movie"):
        return item["tmdb_type"]
    return "movie" if item.get("type") == "movie" else "tv"


def parse_list_titles(payload, service):
    """Titles from one service. Skips any without a TMDB id, since that id is
    what links a title to your taste ratings."""
    titles = []
    for item in payload.get("titles", []):
        if not item.get("tmdb_id"):
            continue
        titles.append({
            "kind": tmdb_kind(item),
            "tmdb_id": item["tmdb_id"],
            "watchmode_id": item.get("id"),
            "imdb_id": item.get("imdb_id"),
            "title": item.get("title"),
            "year": str(item["year"]) if item.get("year") else None,
            "service": service,
        })
    return titles


def parse_releases(payload, service_names):
    """New and upcoming releases, kept only for your services.

    service_names maps Watchmode's service id to your name for it.
    """
    releases = []
    for item in payload.get("releases", []):
        service = service_names.get(item.get("source_id"))
        if not service:
            continue
        releases.append({
            "title": item.get("title"),
            "kind": tmdb_kind(item),
            "tmdb_id": item.get("tmdb_id"),
            "season": item.get("season_number"),
            "service": service,
            "release_date": item.get("source_release_date"),
            "poster_url": item.get("poster_url"),
        })
    return releases


def parse_leaving(payload, service_names):
    """Titles that may leave your services soon."""
    leaving = []
    for item in payload.get("leaving_dates", []):
        service = service_names.get(item.get("provider_id"))
        if not service:
            continue
        leaving.append({
            "title": item.get("title"),
            "season": item.get("season"),
            "service": service,
            "leaving_date": item.get("leaving_date"),
        })
    return leaving


class WatchmodeClient:
    """Makes the actual calls to Watchmode. Tests swap in a fake one."""

    def __init__(self, api_key):
        self.api_key = api_key
        self.requests_made = 0

    def _get(self, path, **params):
        url = f"{API_URL}{path}/?{urllib.parse.urlencode(params)}"
        # The key goes in a header, not the web address, so it can't end up
        # in a log or an error message.
        request = urllib.request.Request(url, headers={"X-API-Key": self.api_key})
        self.requests_made += 1
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)

    def sources(self, region):
        return self._get("/sources", regions=region)

    def list_titles(self, source_id, region, limit):
        return self._get(
            "/list-titles",
            source_ids=source_id,
            regions=region,
            types="movie,tv_series",
            sort_by="popularity_desc",
            limit=limit,
        )

    def releases(self, days_back=7, days_ahead=14):
        today = date.today()
        return self._get(
            "/releases",
            start_date=(today - timedelta(days=days_back)).isoformat(),
            end_date=(today + timedelta(days=days_ahead)).isoformat(),
            limit=250,
        )

    def leaving(self, region):
        # The free plan only shows the next 10 departures in the region.
        return self._get("/title-leaving-dates", regions=region, limit=10)

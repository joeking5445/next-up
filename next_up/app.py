"""Run Next Up in your browser: build your taste and see tonight's picks.

    python -m next_up.app

Then open the address it prints. In a Codespace, click "Open in Browser"
on the pop-up for port 8000.

This uses Python's built-in web server, which is fine for one person on
their own machine. The live version in phase 4 moves to Cloudflare.
"""

import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from next_up import db
from next_up.candidates import build_grid
from next_up.config import PICKS_COUNT, QUICK_FILTERS
from next_up.filters import ONE_OF_A_KIND, chips
from next_up.picks import add_details, award_line, build_picks, rt_scores, score_label
from next_up.tmdb import TmdbClient

STATIC = Path(__file__).parent / "static"
PAGE = STATIC / "index.html"
# Files anyone can load, even before signing in online: the icon and app details.
PUBLIC_FILES = {
    "/apple-touch-icon.png": "image/png",
    "/icon-192.png": "image/png",
    "/icon-512.png": "image/png",
    "/manifest.webmanifest": "application/manifest+json",
}
VIEWER = "me"


def parse_ratings(body):
    """Check what the page sent before saving anything.

    Returns a list of (title, rating) pairs, or raises ValueError.
    """
    data = json.loads(body or "{}")
    items = data.get("ratings")
    if not isinstance(items, list):
        raise ValueError("Expected a list called 'ratings'")
    cleaned = []
    for item in items:
        if item.get("rating") not in db.STORED_RATINGS:
            raise ValueError(f"Unknown rating: {item.get('rating')}")
        cleaned.append((parse_title(item), item["rating"]))
    return cleaned


def parse_title(item):
    """Keep only the title fields, after checking the ones that must be there."""
    if not isinstance(item, dict) or item.get("kind") not in ("tv", "movie") \
            or not isinstance(item.get("tmdb_id"), int) or not item.get("title"):
        raise ValueError("Each title needs a kind, a tmdb_id and a title")
    return {field: item.get(field) for field in db.TITLE_FIELDS}


def parse_dismissal(body):
    """A title, a reason, and for "not_my_genre" the genres turned down."""
    data = json.loads(body or "{}")
    if data.get("reason") not in db.DISMISS_REASONS:
        raise ValueError(f"Unknown reason: {data.get('reason')}")
    genres = check_genres(data.get("genres"))
    if data["reason"] == "not_my_genre" and not genres:
        raise ValueError("Pick at least one genre")
    return parse_title(data), data["reason"], genres


def parse_undo(body):
    """The title to bring back, and the genres its dismissal added."""
    data = json.loads(body or "{}")
    return parse_title(data), check_genres(data.get("genres"))


def check_genres(genres):
    genres = genres or []
    if not isinstance(genres, list) or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in genres) or len(genres) > 10:
        raise ValueError("Genres must be a short list of names")
    return genres


class Handler(BaseHTTPRequestHandler):
    # Set once in main(), shared by every request.
    conn = None
    client = None

    def send(self, status, body, content_type="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/api/picks":
            query = urllib.parse.parse_qs(url.query)
            kind = query.get("kind", [None])[0]
            kind = kind if kind in ("tv", "movie") else None
            filter_key = query.get("filter", [None])[0]
            filter_key = filter_key if filter_key in QUICK_FILTERS or filter_key == ONE_OF_A_KIND else None
            if not db.catalog_with_services(self.conn):
                return self.send(200, {"picks": [], "needs_sync": True,
                                       "message": "No titles from your services yet. In the terminal, run: python -m next_up.sync"})
            try:
                return self.send(200, {"picks": build_picks(
                    self.conn, self.client, VIEWER, kind=kind, filter_key=filter_key,
                    count=None if filter_key == ONE_OF_A_KIND else PICKS_COUNT)})
            except OSError as error:
                return self.send(502, {"error": f"Couldn't get recommendations from TMDB. Check TMDB_API_KEY. ({error})"})
        if self.path == "/":
            return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if self.path in PUBLIC_FILES:
            return self.send(200, (STATIC / self.path.lstrip("/")).read_bytes(), PUBLIC_FILES[self.path])
        if self.path == "/api/filters":
            return self.send(200, {"filters": chips()})
        if self.path == "/api/filters":
            return self.send(200, {"filters": chips()})
        if self.path == "/api/watchlist":
            try:
                items = add_details(self.conn, self.client, db.watchlist_items(self.conn, VIEWER))
            except OSError:
                items = db.watchlist_items(self.conn, VIEWER)
            for item in items:
                # A title that was never in the catalog has never had its scores looked up.
                item["scores"] = score_label(item) if item["in_catalog"] else None
                item["rt_scores"] = rt_scores(item)
                item["award"] = award_line(item)
            return self.send(200, {"items": items})
        if self.path == "/api/grid":
            try:
                return self.send(200, {"titles": build_grid(self.conn, self.client, VIEWER)})
            except OSError as error:
                # Covers no internet and TMDB rejecting the key.
                return self.send(502, {"error": f"Couldn't get titles from TMDB. Check TMDB_API_KEY. ({error})"})
        if self.path == "/api/profile":
            return self.send(200, {
                "counts": db.rating_counts(self.conn, VIEWER),
                "taste": db.taste_titles(self.conn, VIEWER),
                "disliked_genres": sorted(db.disliked_genres(self.conn, VIEWER)),
            })
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            if self.path == "/api/ratings":
                items = parse_ratings(body)
                for title, rating in items:
                    db.save_rating(self.conn, title, rating, VIEWER)
                return self.send(200, {"saved": len(items)})
            if self.path == "/api/dismiss":
                title, reason, genres = parse_dismissal(body)
                new_genres = db.dismiss(self.conn, title, reason, VIEWER, genres)
                return self.send(200, {"dismissed": True, "new_genres": new_genres})
            if self.path == "/api/dismiss/undo":
                title, genres = parse_undo(body)
                db.undo_dismissal(self.conn, title["kind"], title["tmdb_id"], VIEWER, genres)
                return self.send(200, {"undone": True})
            if self.path == "/api/genres/remove":
                genre = json.loads(body or "{}").get("genre")
                if not isinstance(genre, str) or not genre:
                    raise ValueError("Which genre?")
                db.undo_genre(self.conn, genre, VIEWER)
                return self.send(200, {"removed": True})
            if self.path == "/api/watchlist":
                db.add_to_watchlist(self.conn, parse_title(json.loads(body or "{}")), VIEWER)
                return self.send(200, {"saved": True})
            if self.path == "/api/watchlist/remove":
                title = parse_title(json.loads(body or "{}"))
                db.remove_from_watchlist(self.conn, title["kind"], title["tmdb_id"], VIEWER)
                return self.send(200, {"removed": True})
        except ValueError as error:
            return self.send(400, {"error": str(error)})
        self.send(404, {"error": "Not found"})


def main():
    api_key = os.environ.get("TMDB_API_KEY")
    if not api_key:
        print("Set TMDB_API_KEY first. See the README, section 'Build your taste profile'.")
        return 1
    Handler.conn = db.connect(os.environ.get("NEXT_UP_DB", db.DEFAULT_PATH))
    Handler.client = TmdbClient(api_key)
    host = os.environ.get("NEXT_UP_HOST", "127.0.0.1")
    port = int(os.environ.get("NEXT_UP_PORT", "8000"))
    server = HTTPServer((host, port), Handler)
    print(f"Next Up running at http://localhost:{port} (press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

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
from next_up.picks import build_picks
from next_up.tmdb import TmdbClient

PAGE = Path(__file__).parent / "static" / "index.html"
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
        if item.get("kind") not in ("tv", "movie") or not isinstance(item.get("tmdb_id"), int) or not item.get("title"):
            raise ValueError("Each rating needs a kind, a tmdb_id and a title")
        title = {field: item.get(field) for field in db.TITLE_FIELDS}
        cleaned.append((title, item["rating"]))
    return cleaned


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
            kind = urllib.parse.parse_qs(url.query).get("kind", [None])[0]
            kind = kind if kind in ("tv", "movie") else None
            if not db.catalog_with_services(self.conn):
                return self.send(200, {"picks": [], "needs_sync": True,
                                       "message": "No titles from your services yet. In the terminal, run: python -m next_up.sync"})
            try:
                return self.send(200, {"picks": build_picks(self.conn, self.client, VIEWER, kind=kind)})
            except OSError as error:
                return self.send(502, {"error": f"Couldn't get recommendations from TMDB. Check TMDB_API_KEY. ({error})"})
        if self.path == "/":
            return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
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
            })
        self.send(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/api/ratings":
            return self.send(404, {"error": "Not found"})
        length = int(self.headers.get("Content-Length", 0))
        try:
            items = parse_ratings(self.rfile.read(length))
        except ValueError as error:
            return self.send(400, {"error": str(error)})
        for title, rating in items:
            db.save_rating(self.conn, title, rating, VIEWER)
        self.send(200, {"saved": len(items)})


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

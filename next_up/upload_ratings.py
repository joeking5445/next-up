"""One time: copy your ratings from this Codespace up to the online app.

    python -m next_up.upload_ratings https://next-up.YOUR-NAME.workers.dev

It asks for the app's password (nothing shows as you type) and sends your
ratings through the website itself, so the Codespace never needs the
Cloudflare token. Safe to run twice: a rating is saved, not duplicated.
"""

import getpass
import json
import os
import sys
import urllib.error
import urllib.request

from next_up import db

BATCH_SIZE = 100


def rating_payloads(conn, viewer="me"):
    """Every rating, with the title details the website needs."""
    rows = conn.execute(
        """SELECT t.kind, t.tmdb_id, t.title, t.year, t.poster_url, r.rating
           FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
           WHERE r.viewer = ?""",
        (viewer,),
    )
    return [dict(row) for row in rows]


def batches(items, size=BATCH_SIZE):
    return [items[start:start + size] for start in range(0, len(items), size)]


def post_batch(base_url, password, batch):
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/ratings",
        data=json.dumps({"ratings": batch}).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "X-Next-Up-Password": password,
                 "User-Agent": "next-up-upload/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)["saved"]


def main():
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://"):
        print("Give the app's web address, like: python -m next_up.upload_ratings https://next-up.YOUR-NAME.workers.dev")
        return 1
    items = rating_payloads(db.connect(os.environ.get("NEXT_UP_DB", db.DEFAULT_PATH)))
    if not items:
        print("No ratings in this Codespace to upload.")
        return 0
    password = getpass.getpass("App password: ")
    saved = 0
    try:
        for batch in batches(items):
            saved += post_batch(sys.argv[1], password, batch)
    except urllib.error.HTTPError as error:
        print("The password didn't work." if error.code == 401 else f"The app returned an error ({error.code}).")
        return 1
    print(f"Uploaded {saved} ratings. Open the app and check 'Your taste so far'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

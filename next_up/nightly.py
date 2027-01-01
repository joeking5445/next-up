"""Phase 4b: the nightly job that keeps the online app up to date.

    python -m next_up.nightly

GitHub Actions runs this every night (see .github/workflows/nightly.yml).
It can also be started by hand from GitHub's Actions tab.

    python -m next_up.nightly --eval-only

copies the database down and runs only the taste test. It never syncs and
never copies anything back up, so it's safe to run on unmerged code.

1. Copy the database down from Cloudflare D1 into a temporary file.
2. Sync your services and look up scores (same as python -m next_up.sync),
   and check which One of a kind titles are on them.
3. Rank picks three ways (all, shows, movies), look up descriptions and
   genres for them and for My list, and prepare tap-grid titles.
4. Copy the results back up to D1.
"""

import os
import sys
import tempfile
import urllib.error

from next_up import cloud, db, evaluate, one_of_a_kind
from next_up.candidates import build_grid
from next_up.config import GRID_QUEUE_SIZE, PICKS_STORED, PICKS_STORED_ALL, QUICK_FILTERS
from next_up.filters import ONE_OF_A_KIND, chips, filter_list
from next_up.picks import add_details, build_picks
from next_up.sync import omdb_scores, rt_lookup_from, run_sync
from next_up.taste import taste_words
from next_up.tmdb import TmdbClient
from next_up.watchmode import WatchmodeClient

PICK_LISTS = {"all": None, "tv": "tv", "movie": "movie"}

NEEDED = ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "D1_DATABASE_ID",
          "WATCHMODE_API_KEY", "OMDB_API_KEY", "TMDB_API_KEY"]


def prepare(conn, tmdb, log=print):
    """Step 3: tonight's picks, the quick filters, and the next tap-grid titles."""
    catalog = db.catalog_with_services(conn)
    add_details(conn, tmdb, catalog)
    log(f"  details: {len(catalog)} titles checked")
    for list_name, kind in PICK_LISTS.items():
        count = PICKS_STORED_ALL if list_name == "all" else PICKS_STORED
        picks = build_picks(conn, tmdb, kind=kind, count=count)
        db.save_pick_list(conn, list_name, picks)
        log(f"  {list_name}: {len(picks)} picks")
    for key in QUICK_FILTERS:
        picks = build_picks(conn, tmdb, count=PICKS_STORED, filter_key=key)
        db.save_pick_list(conn, filter_list(key), picks)
        log(f"  {QUICK_FILTERS[key]['label']}: {len(picks)} picks")
    picks = build_picks(conn, tmdb, count=None, filter_key=ONE_OF_A_KIND)
    db.save_pick_list(conn, filter_list(ONE_OF_A_KIND), picks)
    log(f"  One of a kind: {len(picks)} ranked")
    db.save_filters(conn, chips())
    words = taste_words(catalog)
    db.save_taste_words(conn, words)
    log(f"  reasons: {len(words)} words to choose from")
    grid = build_grid(conn, tmdb, size=GRID_QUEUE_SIZE)
    db.save_grid_queue(conn, grid)
    log(f"  tap grid: {len(grid)} titles ready")
    saved = db.watchlist_items(conn)
    add_details(conn, tmdb, saved)
    log(f"  My list: details for {len(saved)} titles")
    log(evaluate.report(evaluate.run(add_details(conn, tmdb, db.rated_titles(conn)), catalog, db.links_for(conn))))


def run_nightly(d1, conn, watchmode, score_lookup, tmdb, log=print, rt_lookup=None):
    log("Copying the database down from Cloudflare...")
    cloud.ensure_schema(d1)
    cloud.copy_down(d1, conn)
    result = run_sync(conn, watchmode, score_lookup, log=log, rt_lookup=rt_lookup,
                      add_titles=lambda c: one_of_a_kind.refresh(c, tmdb, log=log))
    log("Ranking picks and preparing the tap grid...")
    prepare(conn, tmdb, log)
    log("Copying results up to Cloudflare...")
    cloud.copy_up(conn, d1)
    return result


def eval_only():
    env = os.environ
    d1 = cloud.D1Client(env["CLOUDFLARE_ACCOUNT_ID"], env["D1_DATABASE_ID"], env["CLOUDFLARE_API_TOKEN"])
    with tempfile.TemporaryDirectory() as folder:
        conn = db.connect(os.path.join(folder, "next_up.db"))
        print("Copying the database down from Cloudflare (read only)...")
        cloud.copy_down(d1, conn)
        print(evaluate.evaluate_database(conn))
    return 0


def main():
    if "--eval-only" in sys.argv[1:]:
        return eval_only()
    missing = [name for name in NEEDED if not os.environ.get(name)]
    if not os.environ.get("CLOUDFLARE_API_TOKEN"):
        # Not set up yet: finish quietly so the nightly run doesn't show as failed.
        print("Cloudflare isn't set up yet, so there's nothing to update. See docs/phase-4b-plan.md.")
        return 0
    if missing:
        print("Missing secrets: " + ", ".join(missing) + ". See docs/phase-4b-plan.md.")
        return 1
    env = os.environ
    d1 = cloud.D1Client(env["CLOUDFLARE_ACCOUNT_ID"], env["D1_DATABASE_ID"], env["CLOUDFLARE_API_TOKEN"])
    with tempfile.TemporaryDirectory() as folder:
        conn = db.connect(os.path.join(folder, "next_up.db"))
        try:
            result = run_nightly(
                d1, conn,
                WatchmodeClient(env["WATCHMODE_API_KEY"]),
                lambda imdb_id: omdb_scores(imdb_id, env["OMDB_API_KEY"]),
                TmdbClient(env["TMDB_API_KEY"]),
                # Optional: without a key the job still runs, minus audience scores.
                rt_lookup=rt_lookup_from(env),
            )
        except urllib.error.HTTPError as error:
            print(f"A service returned an error ({error.code}) at {error.url.split('?')[0]}. "
                  "A 401 or 403 usually means a key or token is wrong.")
            return 1
        except RuntimeError as error:
            print(f"The cloud database refused a query: {error}")
            return 1
    print(f"\nDone. Scores looked up: {result['scored']}. Watchmode requests: {result['watchmode_requests']}. "
          f"Cloudflare requests: {d1.requests_made}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

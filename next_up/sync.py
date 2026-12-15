"""Phase 3: refresh what's on your services, then add scores.

    python -m next_up.sync

What it does, in order:
1. For each service in MY_SERVICES, saves its most popular titles.
2. Saves what's new or coming soon on your services.
3. Saves what may be leaving soon.
4. Looks up scores on OMDb for titles that don't have them yet.

For now you run this yourself in the Codespace. In phase 4 the database
moves to Cloudflare and the sync runs on its own every night.
"""

import os
import sys
import urllib.error

from next_up import db
from next_up.config import MY_SERVICES, REGION, SCORE_LOOKUPS_PER_SYNC, TITLES_PER_SERVICE
from next_up.omdb import extract_scores, fetch_by_imdb_id, to_number
from next_up.watchmode import WatchmodeClient, parse_leaving, parse_list_titles, parse_releases


class OmdbLimitReached(Exception):
    pass


def omdb_scores(imdb_id, api_key):
    """Scores for one title as numbers from 0 to 100."""
    record = fetch_by_imdb_id(imdb_id, api_key)
    if record.get("Response") == "False":
        if "limit" in (record.get("Error") or "").lower():
            raise OmdbLimitReached()
        return {}
    return {name: to_number(value) for name, value in extract_scores(record).items()}


def run_sync(conn, watchmode, score_lookup, services=MY_SERVICES, region=REGION,
             titles_per_service=TITLES_PER_SERVICE, max_lookups=SCORE_LOOKUPS_PER_SYNC, log=print):
    """Do the four steps. The internet clients are passed in so tests can use fakes."""
    service_names = {service_id: name for name, service_id in services.items()}

    log("Checking your services...")
    for name, service_id in services.items():
        titles = parse_list_titles(watchmode.list_titles(service_id, region, titles_per_service), name)
        db.replace_service_titles(conn, name, titles)
        log(f"  {name}: {len(titles)} titles")
    db.drop_services_not_in(conn, services.keys())

    log("Checking what's new and what's leaving...")
    arrivals = parse_releases(watchmode.releases(), service_names)
    db.replace_arrivals(conn, arrivals)
    departures = parse_leaving(watchmode.leaving(region), service_names)
    db.replace_departures(conn, departures)

    needing = db.titles_needing_scores(conn, max_lookups)
    log(f"Looking up scores for {len(needing)} titles...")
    looked_up = 0
    for title in needing:
        try:
            scores = score_lookup(title["imdb_id"])
        except OmdbLimitReached:
            log("  OMDb's daily limit is reached. The rest get scored on the next sync.")
            break
        db.save_scores(conn, title["kind"], title["tmdb_id"], scores)
        looked_up += 1
        if looked_up % 50 == 0:
            log(f"  {looked_up} of {len(needing)} done")

    db.record_sync(conn, watchmode.requests_made, looked_up)
    return {"arrivals": arrivals, "departures": departures, "scored": looked_up,
            "watchmode_requests": watchmode.requests_made}


def print_report(conn, result):
    print("\nYour services")
    for row in db.catalog_summary(conn):
        line = f"  {row['service']}: {row['titles']} titles, {row['with_rt']} with a Rotten Tomatoes score"
        if row["checked"] < row["titles"]:
            line += f" ({row['checked']} of {row['titles']} checked so far)"
        print(line)

    print("\nNew and coming soon")
    arrivals = sorted(result["arrivals"], key=lambda a: a["release_date"] or "")
    if not arrivals:
        print("  Nothing in the last week or next two weeks.")
    for item in arrivals[:15]:
        season = f" (season {item['season']})" if item["season"] else ""
        print(f"  {item['release_date']}  {item['title']}{season} on {item['service']}")
    if len(arrivals) > 15:
        print(f"  ...and {len(arrivals) - 15} more")

    print("\nMay leave soon")
    if not result["departures"]:
        print("  None of the next 10 departures are on your services. (The free plan only shows 10.)")
    for item in result["departures"]:
        season = f" (season {item['season']})" if item["season"] else ""
        print(f"  may leave by {item['leaving_date']}  {item['title']}{season} on {item['service']}")

    print(f"\nScores looked up: {result['scored']}. Watchmode requests used: {result['watchmode_requests']}.")


def main():
    watchmode_key = os.environ.get("WATCHMODE_API_KEY")
    omdb_key = os.environ.get("OMDB_API_KEY")
    if not watchmode_key or not omdb_key:
        print("Set WATCHMODE_API_KEY and OMDB_API_KEY first. See the README, section 'Sync your services'.")
        return 1
    conn = db.connect(os.environ.get("NEXT_UP_DB", db.DEFAULT_PATH))
    try:
        result = run_sync(conn, WatchmodeClient(watchmode_key), lambda imdb_id: omdb_scores(imdb_id, omdb_key))
    except urllib.error.HTTPError as error:
        service = "Watchmode" if "watchmode" in error.url else "OMDb"
        if error.code == 401:
            print(f"{service} rejected the key. Check that the secret holds the right key and that it's activated.")
        elif error.code == 429:
            print(f"{service} says too many requests. Wait a minute and try again.")
        else:
            print(f"{service} returned an error ({error.code}). Try again in a few minutes.")
        return 1
    except urllib.error.URLError as error:
        print(f"Couldn't reach the internet: {error.reason}")
        return 1
    print_report(conn, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())

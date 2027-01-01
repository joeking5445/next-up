"""Phase 4a: rank tonight's picks.

    python -m next_up.picks            your top 10
    python -m next_up.picks tv         shows only
    python -m next_up.picks movie      movies only
    python -m next_up.picks music      one quick filter (any key in QUICK_FILTERS)

Each title on your services gets two numbers:
- Quality (0 to 100): Rotten Tomatoes, IMDb and Metacritic combined, using
  SCORE_WEIGHTS in config.py. A missing score is left out, and the others
  fill in.
- Taste match (0 to 100%): how strongly the titles you loved and liked point
  to it, using TMDB's "people who liked this also liked" lists.

Final score = quality x (1 + taste match). A perfect taste match doubles a
title's score. No match leaves it at its quality, so a great title you have
no history with can still make the list.

A title in a genre you turned down ("Not my genre") counts half. It isn't
banned, so a great one can still get through.

Phase 7a adds a taste profile (taste.py): which genres and keywords show up
in what you loved and what you bailed on. The TMDB links lead, and the
profile adds a smaller amount on top (PROFILE_WEIGHT in config.py). The taste
test showed that letting the profile compete with the links on equal terms
made the ranking worse: it boosted too many titles that share common
keywords and crowded out the strong links.
"""

import os
import re
import sys
from datetime import datetime, timedelta, timezone

from next_up import db
from next_up.config import PICKS_COUNT, PROFILE_WEIGHT, QUICK_FILTERS, SCORE_WEIGHTS
from next_up.filters import ONE_OF_A_KIND, matches
from next_up.taste import Profile, label
from next_up.tmdb import TmdbClient

# Points toward a taste match from each title that points to a pick.
LOVED_POINTS = 2
LIKED_POINTS = 1
# Points needed for a 100% match: two loved titles, or one loved and two liked.
FULL_MATCH_POINTS = 4

# How much a title in a turned-down genre still counts.
DISLIKED_GENRE_FACTOR = 0.5

# How far a title the profile thinks you'd dislike can drop: half, at worst.
PROFILE_PENALTY = 0.5

# How often to re-ask TMDB for a loved title's recommendations.
LINKS_MAX_AGE_DAYS = 7

SCORE_FIELDS = {"rotten_tomatoes": "rt_score", "imdb": "imdb_score", "metacritic": "metacritic_score"}


def quality(title, weights=SCORE_WEIGHTS):
    """A weighted average of the scores this title has, from 0 to 100."""
    total = weight_used = 0
    for name, weight in weights.items():
        value = title.get(SCORE_FIELDS[name])
        if value is not None and weight > 0:
            total += value * weight
            weight_used += weight
    return round(total / weight_used) if weight_used else None


def taste_match(ratings):
    """0 to 100, from the ratings of your titles that point to this one."""
    points = sum(LOVED_POINTS if rating == "loved" else LIKED_POINTS for rating in ratings)
    return min(points, FULL_MATCH_POINTS) * 100 // FULL_MATCH_POINTS


def final_score(quality_score, match, dislike=0.0):
    """match: 0 to 100. dislike: 0 to 1, from the taste profile."""
    return round(quality_score * (1 + match / 100) * (1 - PROFILE_PENALTY * dislike))


# A profile score above this counts as a real reason to mention.
PROFILE_REASON_THRESHOLD = 0.15


def reason(because, profile_score=0.0, top_features=(), said=()):
    """A short, human reason for the pick."""
    loved = [b["title"] for b in because if b["rating"] == "loved"]
    liked = [b["title"] for b in because if b["rating"] != "loved"]
    you_like = "you said you like " + " and ".join(label(f) for f in said) if said else ""
    if loved or liked:
        start = "Because you loved " + join_names(loved) if loved else "Because you liked " + join_names(liked)
        return f"{start}, and {you_like}" if said else start
    if said:
        return you_like[0].upper() + you_like[1:]
    if profile_score >= PROFILE_REASON_THRESHOLD and top_features:
        return "Fits your taste for " + " and ".join(label(f) for f in top_features)
    return "Highly rated on your services"


def join_names(names):
    if len(names) > 2:
        return f"{names[0]}, {names[1]} and {len(names) - 2} more"
    return " and ".join(names)


def rt_label(name, value, checked):
    """One Rotten Tomatoes score, or a plain note that there isn't one."""
    if value is not None:
        return f"{name} {value}%"
    return f"{name}: no score" if checked else f"{name}: not checked yet"


def rt_scores(title):
    """Both Rotten Tomatoes scores, always. This is the line on the card.

    Same as rtScores() in worker/src/data.js.
    """
    checked = title.get("rt_checked_at")
    return ", ".join([rt_label("RT critics", title.get("rt_score"), checked),
                      rt_label("RT audience", title.get("rt_audience_score"), checked)])


def score_label(title):
    """Every score as one line, Rotten Tomatoes first. This is in the details sheet.

    Same as scoreText() in worker/src/data.js.
    """
    parts = [rt_scores(title)]
    if title.get("imdb_score") is not None:
        parts.append(f"IMDb {title['imdb_score'] / 10:.1f}")
    if title.get("metacritic_score") is not None:
        parts.append(f"Metacritic {title['metacritic_score']}")
    return ", ".join(parts)


def award_line(title):
    """The big award a title won, such as "Won 4 Oscars", or None. This is on the card.

    Nominations and smaller awards are left for the details sheet.
    Same as awardLine() in worker/src/data.js.
    """
    won = re.match(r"Won \d+ [^.\d]*[^.\d\s]", title.get("awards") or "")
    return won.group() if won else None


def genre_list(title):
    return [g.strip() for g in (title.get("genres") or "").split(",") if g.strip()]


def taste(because, profile, title, weight=PROFILE_WEIGHT):
    """(match 0 to 100, dislike 0 to 1, profile score, top features).

    The links lead; the profile adds up to weight x 100 on top, and can pull
    a title down by up to weight x PROFILE_PENALTY.
    """
    link_match = taste_match(b["rating"] for b in because)
    profile_score, top = profile.score(title) if profile else (0.0, [])
    match = min(100, link_match + round(weight * max(profile_score, 0) * 100))
    return match, weight * max(-profile_score, 0), profile_score, top


def rank(catalog, links, excluded, weights=SCORE_WEIGHTS, kind=None, count=PICKS_COUNT, disliked=frozenset(),
         profile=None, profile_weight=PROFILE_WEIGHT):
    """Score every title and return the best ones. No internet needed."""
    picks = []
    for title in catalog:
        key = (title["kind"], title["tmdb_id"])
        if key in excluded or (kind and title["kind"] != kind):
            continue
        quality_score = quality(title, weights)
        if quality_score is None:
            continue
        because = sorted(links.get(key, []), key=lambda b: b["rating"] != "loved")
        match, dislike, profile_score, top = taste(because, profile, title, profile_weight)
        score = final_score(quality_score, match, dislike)
        if disliked and set(genre_list(title)) & disliked:
            score = round(score * DISLIKED_GENRE_FACTOR)
        picks.append({
            **title,
            "quality": quality_score,
            "match": match,
            "score": score,
            "reason": reason(because, profile_score, top, profile.said(title) if profile else ()),
            "scores": score_label(title),
            "rt_scores": rt_scores(title),
            "award": award_line(title),
        })
    picks.sort(key=lambda p: (-p["score"], -p["quality"], p["title"]))
    return picks[:count]


def is_fresh(fetched_at, max_age_days=LINKS_MAX_AGE_DAYS):
    if not fetched_at:
        return False
    return datetime.now(timezone.utc) - datetime.fromisoformat(fetched_at) < timedelta(days=max_age_days)


def refresh_links(conn, client, viewer="me"):
    """Ask TMDB for recommendations for any loved or liked title not asked recently."""
    fetched = 0
    for title in db.taste_titles(conn, viewer):
        if not is_fresh(db.links_fetched_at(conn, title)):
            db.save_links(conn, title, client.recommendations(title))
            fetched += 1
    return fetched


def add_details(conn, client, titles):
    """Add description, genres, trailer and the rest to each title.

    Each title is looked up on TMDB once and saved, so later calls are free.
    """
    keys = [(t["kind"], t["tmdb_id"]) for t in titles]
    saved = db.details_for(conn, keys)
    for title in titles:
        key = (title["kind"], title["tmdb_id"])
        # Titles saved before keywords existed are looked up once more.
        if key not in saved or saved[key].get("keywords") is None:
            found = client.details(*key)
            if found:
                db.save_details(conn, found)
                saved[key] = {field: found.get(field) for field in db.DETAIL_FIELDS}
                if not title.get("poster_url"):
                    title["poster_url"] = found.get("poster_url")
        title.update(saved.get(key, {}))
        title["trailer_url"] = f"https://www.youtube.com/watch?v={title['trailer_key']}" if title.get("trailer_key") else None
        title["imdb_url"] = f"https://www.imdb.com/title/{title['imdb_id']}/" if title.get("imdb_id") else None
    return titles


def build_picks(conn, client, viewer="me", kind=None, weights=SCORE_WEIGHTS, count=PICKS_COUNT, filter_key=None):
    refresh_links(conn, client, viewer)
    links = db.links_for(conn, viewer)
    excluded = db.rated_keys(conn, viewer, include_not_seen=False) | db.hidden_keys(conn, viewer)
    # The taste profile needs genres and keywords for every title on your
    # services and everything you've rated. Each is looked up once, then saved.
    catalog = add_details(conn, client, db.catalog_with_services(conn))
    rated = add_details(conn, client, db.rated_titles(conn, viewer))
    profile = Profile.build(rated, catalog + rated)
    if filter_key == ONE_OF_A_KIND:
        special = db.one_of_a_kind(conn)
        catalog = [{**title, **special[key]} for title in catalog
                   if (key := (title["kind"], title["tmdb_id"])) in special]
        # Titles on My list stay here, so you can see what you've found so far.
        saved = {(t["kind"], t["tmdb_id"]) for t in db.watchlist_items(conn, viewer)}
        excluded -= saved
        for title in catalog:
            title["saved"] = (title["kind"], title["tmdb_id"]) in saved
    elif filter_key:
        catalog = [title for title in catalog if matches(title, QUICK_FILTERS[filter_key])]
    return rank(catalog, links, excluded, weights, kind, count, db.disliked_genres(conn, viewer), profile)


def main():
    api_key = os.environ.get("TMDB_API_KEY")
    if not api_key:
        print("Set TMDB_API_KEY first.")
        return 1
    args = sys.argv[1:]
    kind = next((a for a in args if a in ("tv", "movie")), None)
    filter_key = next((a for a in args if a in QUICK_FILTERS or a == ONE_OF_A_KIND), None)
    conn = db.connect(os.environ.get("NEXT_UP_DB", db.DEFAULT_PATH))
    if not db.catalog_with_services(conn):
        print("No titles from your services yet. Run the sync first: python -m next_up.sync")
        return 1
    print(f"Weights: {SCORE_WEIGHTS}\n")
    for number, pick in enumerate(build_picks(conn, TmdbClient(api_key), kind=kind, filter_key=filter_key), start=1):
        year = f" ({pick['year']})" if pick["year"] else ""
        print(f"{number:>2}. {pick['title']}{year} on {pick['services']}")
        print(f"    Score {pick['score']}: quality {pick['quality']}, raised {pick['match']}% by taste match")
        print(f"    {pick['reason']}. {pick['scores']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

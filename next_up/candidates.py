"""Choose which titles go in the tap grid.

The idea: start from what you loved, ask TMDB what people who loved those
titles also liked, then mix the answers so no single show takes over.
"""

from next_up import db
from next_up.config import GRID_SIZE, MAX_TASTE_DRIVERS
from next_up.seeds import SEED_TITLES
from next_up.tmdb import KIND_FOR_TYPE


def title_key(title):
    return (title["kind"], title["tmdb_id"])


def mix(rec_lists, skip, size):
    """Take one title from each list in turn, skipping repeats and anything in skip.

    Taking turns matters: without it, the first loved show would fill the
    whole grid with its own recommendations.
    """
    grid, seen = [], set(skip)
    longest = max((len(recs) for recs in rec_lists), default=0)
    for position in range(longest):
        for recs in rec_lists:
            if position >= len(recs):
                continue
            title = recs[position]
            if title_key(title) in seen:
                continue
            grid.append(title)
            seen.add(title_key(title))
            if len(grid) == size:
                return grid
    return grid


def load_seeds(conn, client, viewer="me"):
    """Find each seed on TMDB and save its rating, unless it's already rated."""
    for seed in SEED_TITLES:
        found = client.find(seed["title"], KIND_FOR_TYPE[seed["type"]], seed.get("year"))
        if found:
            db.save_rating(conn, found, seed["rating"], viewer, replace=False)


def build_grid(conn, client, viewer="me", size=GRID_SIZE):
    """The next round of titles to tap."""
    load_seeds(conn, client, viewer)
    drivers = db.taste_titles(conn, viewer, limit=MAX_TASTE_DRIVERS)
    rec_lists = [client.recommendations(title) for title in drivers]
    return mix(rec_lists, db.rated_keys(conn, viewer), size)

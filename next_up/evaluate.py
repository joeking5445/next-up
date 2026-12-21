"""Does the taste profile find what you love better than before?

    python -m next_up.evaluate

A hide-and-seek test, run on your own ratings:

1. Hide a quarter of the titles you loved.
2. Build the taste from everything else you rated.
3. Mix the hidden favorites in with every title on your services you
   haven't rated, and rank them all on taste alone (quality is left out,
   because the question is "does it know what you like?").
4. Hit rate = the share of hidden favorites that land in the top 20.

It compares the old ranking (TMDB "people who liked" links only) with the
new one (links plus the taste profile) across a grid of PROFILE_WEIGHT and
TASTE_STRENGTH values, and averages five different random splits so one
lucky split doesn't decide.
No internet needed after the nightly job has saved the details.
"""

import os
import random
import sys

from next_up import db
from next_up.picks import taste
from next_up.taste import Profile

TOP = 20
SPLITS = 5
HIDDEN_SHARE = 0.25
STRENGTHS = (3, 5, 8)
WEIGHTS = (0.1, 0.25, 0.5, 1.0)


def multiplier(match, dislike):
    return (1 + match / 100) * (1 - 0.5 * dislike)


def hit_rate(hidden, candidates, score):
    ranked = sorted(candidates, key=score, reverse=True)[:TOP]
    top = {(t["kind"], t["tmdb_id"]) for t in ranked}
    return sum((t["kind"], t["tmdb_id"]) in top for t in hidden) / len(hidden)


def run(rated, catalog, links, seed=7, splits=SPLITS, strengths=STRENGTHS, weights=WEIGHTS):
    """Average hit rates: {"old": x, (weight, strength): y, ...}. rated and catalog need genres and keywords."""
    loved = [t for t in rated if t["rating"] == "loved" and (t.get("genres") or t.get("keywords"))]
    if len(loved) < 4:
        return None
    rated_keys = {(t["kind"], t["tmdb_id"]) for t in rated}
    unknown = [t for t in catalog if (t["kind"], t["tmdb_id"]) not in rated_keys]
    rng = random.Random(seed)
    combos = [(w, s) for w in weights for s in strengths]
    totals = {"old": 0.0, **{combo: 0.0 for combo in combos}}
    for _ in range(splits):
        hidden = rng.sample(loved, max(1, round(len(loved) * HIDDEN_SHARE)))
        hidden_keys = {(t["kind"], t["tmdb_id"]) for t in hidden}
        visible = [t for t in rated if (t["kind"], t["tmdb_id"]) not in hidden_keys]
        # Links from a hidden title would give the answer away.
        seen_links = {key: [b for b in found if b["from"] not in hidden_keys] for key, found in links.items()}
        candidates = hidden + unknown
        # Shuffle first: when scores tie, the order going in decides, and the
        # hidden favorites must not win ties just by being listed first.
        rng.shuffle(candidates)
        profile = Profile.build(visible, catalog + rated)

        def because(title):
            return seen_links.get((title["kind"], title["tmdb_id"]), [])

        totals["old"] += hit_rate(hidden, candidates, lambda t: multiplier(*taste(because(t), None, t)[:2]))
        for weight, strength in combos:
            scorer = StrengthProfile(profile, strength)
            totals[(weight, strength)] += hit_rate(
                hidden, candidates, lambda t: multiplier(*taste(because(t), scorer, t, weight)[:2]))
    return {name: total / splits for name, total in totals.items()}


class StrengthProfile:
    """The same profile, scored at a chosen TASTE_STRENGTH."""

    def __init__(self, profile, strength):
        self.profile, self.strength = profile, strength

    def score(self, title):
        return self.profile.score(title, self.strength)


def best(results):
    """The best (weight, strength). Ties go to the smaller weight: the simpler change wins."""
    combos = [c for c in results if c != "old"]
    return max(combos, key=lambda c: (results[c], -c[0], -c[1]))


def report(results):
    if results is None:
        return "Taste test: needs at least 4 loved titles with details. Rate a few more, then try again."
    top = best(results)
    weights = sorted({c[0] for c in results if c != "old"})
    strengths = sorted({c[1] for c in results if c != "old"})
    lines = [f"Taste test: how many hidden favorites land in the top {TOP}",
             f"  Old ranking (TMDB links only): {results['old']:.0%}",
             "  New ranking by PROFILE_WEIGHT (rows) and TASTE_STRENGTH (columns):",
             "    weight  " + "".join(f"{f'strength {s}':>13}" for s in strengths)]
    for w in weights:
        cells = "".join(f"{results[(w, s)]:>12.0%}" + ("*" if (w, s) == top else " ") for s in strengths)
        lines.append(f"    {w:<7} {cells}")
    verdict = "beats" if results[top] > results["old"] else "does not beat"
    lines.append(f"  Best: weight {top[0]}, strength {top[1]} at {results[top]:.0%} (marked *), which {verdict} the old ranking.")
    return "\n".join(lines)


def evaluate_database(conn):
    """Run the taste test on a database, using details already saved."""
    catalog = db.catalog_with_services(conn)
    rated = db.rated_titles(conn)
    for group in (catalog, rated):
        details = db.details_for(conn, [(t["kind"], t["tmdb_id"]) for t in group])
        for title in group:
            title.update(details.get((title["kind"], title["tmdb_id"]), {}))
    return report(run(rated, catalog, db.links_for(conn)))


def main():
    print(evaluate_database(db.connect(os.environ.get("NEXT_UP_DB", db.DEFAULT_PATH))))
    return 0


if __name__ == "__main__":
    sys.exit(main())

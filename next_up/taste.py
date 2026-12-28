"""A taste profile from your ratings, built from genres and keywords.

Every title has genres (Drama, Documentary) and TMDB keywords (nfl, high
fantasy, heist). The profile asks: across the titles you've rated, which of
these show up in the ones you loved, and which in the ones you bailed on?

1. Each rating counts: loved +2, liked +1, meh -1, bailed -2.
2. A feature's affinity is the total of those, divided by (times seen + 2).
   The "+ 2" keeps one lucky title from making a keyword look like a passion.
3. Rare features count more than common ones. "nfl" says more about a title
   than "based on novel or book", which a big share of titles have. This is
   the "inverse document frequency" idea search engines use.
4. A title's taste score adds up its features, then squashes the total into
   -1 to 1 with tanh, so no title gets an unlimited boost or penalty.
   TASTE_STRENGTH in config.py sets how quickly scores approach those limits.

You can also say what you liked about a title ("heist"). That word then
counts as if you'd rated REASON_BOOST more titles with it the same way, and
it counts even if TMDB never tagged the title with it.
"""

import math
from collections import Counter, defaultdict

from next_up.config import NOT_REASONS, REASON_BOOST, REASON_MIN_TITLES, TASTE_STRENGTH

RATING_WEIGHTS = {"loved": 2, "liked": 1, "meh": -1, "bailed": -2}
SMOOTHING = 2


def split(text):
    return [part.strip() for part in (text or "").split(",") if part.strip()]


def features(title):
    """Everything the profile can learn from: genres and keywords."""
    return ({f"genre:{g}" for g in split(title.get("genres"))}
            | {f"kw:{k.lower()}" for k in split(title.get("keywords"))})


def label(feature):
    """A feature as people would say it: "genre:Documentary" becomes "documentary"."""
    return feature.split(":", 1)[1].lower()


def taste_words(catalog, min_titles=REASON_MIN_TITLES):
    """The words you can give as a reason, with how many titles have each."""
    counts = Counter()
    for title in catalog:
        counts.update(features(title))
    return [{"feature": f, "label": label(f), "titles": n} for f, n in sorted(counts.items())
            if n >= min_titles and (f.startswith("genre:") or label(f) not in NOT_REASONS)
            and not label(f).startswith("based on")]


class Profile:
    def __init__(self, affinity, idf, unseen_idf, chosen=frozenset()):
        self.chosen = chosen
        self.affinity = affinity
        self.idf = idf
        self.unseen_idf = unseen_idf

    @classmethod
    def build(cls, rated, corpus, reason_boost=REASON_BOOST):
        """rated: titles with a "rating". corpus: every title, to tell rare from common."""
        df = Counter()
        size = 0
        for title in corpus:
            size += 1
            df.update(features(title))
        idf = {feature: math.log((size + 1) / (count + 1)) for feature, count in df.items()}
        totals, counts = defaultdict(float), Counter()
        chosen = set()
        for title in rated:
            weight = RATING_WEIGHTS.get(title.get("rating"))
            if weight is None:
                continue
            for feature in features(title):
                totals[feature] += weight
                counts[feature] += 1
            # Reasons say what you liked, so they stop counting if you later
            # change the rating to meh or bailed.
            if weight > 0 and reason_boost > 0:
                for feature in title.get("reasons", []):
                    totals[feature] += weight * reason_boost
                    counts[feature] += reason_boost
                    chosen.add(feature)
        affinity = {feature: totals[feature] / (counts[feature] + SMOOTHING) for feature in totals}
        return cls(affinity, idf, math.log(size + 1), frozenset(chosen))

    def said(self, title):
        """Up to two things you said you like that this title has, rarest first."""
        found = features(title) & self.chosen
        return sorted(found, key=lambda f: (-self.idf.get(f, self.unseen_idf), f))[:2]

    def score(self, title, strength=TASTE_STRENGTH):
        """(-1 to 1, the two features that helped most)."""
        own = features(title)
        if not own:
            return 0.0, []
        contributions = {f: self.affinity[f] * self.idf.get(f, self.unseen_idf) for f in own if f in self.affinity}
        raw = sum(contributions.values()) / math.sqrt(len(own))
        # Ties go to keywords (more specific than genres), then alphabetical,
        # so the same title always gets the same reason.
        ordered = sorted(contributions.items(), key=lambda pair: (-pair[1], not pair[0].startswith("kw:"), pair[0]))
        top = [f for f, c in ordered if c > 0][:2]
        return math.tanh(raw / strength), top

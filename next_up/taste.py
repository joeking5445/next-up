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
"""

import math
from collections import Counter, defaultdict

from next_up.config import TASTE_STRENGTH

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


class Profile:
    def __init__(self, affinity, idf, unseen_idf):
        self.affinity = affinity
        self.idf = idf
        self.unseen_idf = unseen_idf

    @classmethod
    def build(cls, rated, corpus):
        """rated: titles with a "rating". corpus: every title, to tell rare from common."""
        df = Counter()
        size = 0
        for title in corpus:
            size += 1
            df.update(features(title))
        idf = {feature: math.log((size + 1) / (count + 1)) for feature, count in df.items()}
        totals, counts = defaultdict(float), Counter()
        for title in rated:
            weight = RATING_WEIGHTS.get(title.get("rating"))
            if weight is None:
                continue
            for feature in features(title):
                totals[feature] += weight
                counts[feature] += 1
        affinity = {feature: totals[feature] / (counts[feature] + SMOOTHING) for feature in totals}
        return cls(affinity, idf, math.log(size + 1))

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

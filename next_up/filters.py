"""Quick filters: decide whether a title fits a chip like "Music" or "Feel-good".

The rules live in QUICK_FILTERS in config.py. A title fits a chip when:
- it has one of the chip's genres, or
- one of its TMDB keywords contains one of the chip's words as a whole word
  (so "band" matches "rock band" but not "husband"), and
- it has none of the chip's "exclude" genres.
"""

import re

from next_up.config import QUICK_FILTERS

# This chip's titles are chosen by hand, in one_of_a_kind.py, not by a rule.
ONE_OF_A_KIND = "one_of_a_kind"


def split(text):
    return [part.strip() for part in (text or "").split(",") if part.strip()]


def word_in(word, phrase):
    return re.search(rf"(?<![a-z0-9]){re.escape(word.lower())}(?![a-z0-9])", phrase.lower()) is not None


def matches(title, rule):
    genres = set(split(title.get("genres")))
    if genres & set(rule.get("exclude", [])):
        return False
    if genres & set(rule.get("genres", [])):
        return True
    keywords = split(title.get("keywords"))
    return any(word_in(word, keyword) for word in rule.get("keywords", []) for keyword in keywords)


def filter_list(key):
    """The name a chip's saved picks are stored under."""
    return f"filter:{key}"


def chips(filters=QUICK_FILTERS):
    return [{"key": ONE_OF_A_KIND, "label": "One of a kind"},
            *({"key": key, "label": rule["label"]} for key, rule in filters.items())]

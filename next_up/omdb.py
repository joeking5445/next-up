"""Talk to OMDb, a free service with IMDb, Rotten Tomatoes and Metacritic scores,
and a one-line awards summary.

Two jobs, kept separate on purpose:
- fetch_title() goes over the internet and returns OMDb's raw answer.
- extract_scores() turns that raw answer into the three scores we care about.

Keeping them apart means the tests can check extract_scores() with a saved
example answer, without calling the internet or using a key.
"""

import json
import re
import urllib.parse
import urllib.request

OMDB_URL = "https://www.omdbapi.com/"

# OMDb's names for each source, mapped to the short names this app uses.
SOURCE_NAMES = {
    "Internet Movie Database": "imdb",
    "Rotten Tomatoes": "rotten_tomatoes",
    "Metacritic": "metacritic",
}


def fetch_title(title, api_key):
    """Ask OMDb about one title and return its answer as a dictionary."""
    query = urllib.parse.urlencode({"t": title, "apikey": api_key})
    with urllib.request.urlopen(f"{OMDB_URL}?{query}", timeout=10) as response:
        return json.load(response)


def extract_scores(record):
    """Pull the three scores out of an OMDb answer.

    A score OMDb doesn't have comes back as None. That's common for TV
    series, which often have an IMDb score but no Rotten Tomatoes score.
    """
    scores = {"imdb": None, "rotten_tomatoes": None, "metacritic": None}
    for rating in record.get("Ratings", []):
        short_name = SOURCE_NAMES.get(rating.get("Source"))
        if short_name:
            scores[short_name] = rating.get("Value")
    return scores


def extract_awards(record):
    """OMDb's awards summary, such as "Won 4 Oscars. 157 wins & 220 nominations total".

    None when it has none. OMDb names only a title's biggest award.
    """
    text = (record.get("Awards") or "").strip()
    if not text or text == "N/A":
        return None
    # The two halves sometimes arrive run together, as in "Won 2 BAFTA 5 wins".
    return re.sub(r"^((?:Won|Nominated for) \d+ [A-Za-z ]*[A-Za-z]) ?(?=\d+ (?:win|nomination))", r"\1. ", text)


def fetch_by_imdb_id(imdb_id, api_key):
    """Ask OMDb about one title by its IMDb id (like tt0903747).

    The id is exact, so this never matches the wrong show the way a name can.
    """
    query = urllib.parse.urlencode({"i": imdb_id, "apikey": api_key})
    with urllib.request.urlopen(f"{OMDB_URL}?{query}", timeout=10) as response:
        return json.load(response)


def to_number(value):
    """Turn any of OMDb's score formats into a whole number from 0 to 100.

    "9.5/10" becomes 95, "96%" becomes 96, "88/100" becomes 88. Putting all
    three on one scale is what lets phase 4 compare and combine them.
    """
    if not value or value == "N/A":
        return None
    try:
        if value.endswith("%"):
            return round(float(value[:-1]))
        if "/" in value:
            score, out_of = value.split("/")
            return round(float(score) / float(out_of) * 100)
    except ValueError:
        return None
    return None

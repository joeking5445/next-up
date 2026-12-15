"""Talk to OMDb, a free service with IMDb, Rotten Tomatoes and Metacritic scores.

Two jobs, kept separate on purpose:
- fetch_title() goes over the internet and returns OMDb's raw answer.
- extract_scores() turns that raw answer into the three scores we care about.

Keeping them apart means the tests can check extract_scores() with a saved
example answer, without calling the internet or using a key.
"""

import json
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

"""Talk to MDBList, a free service that has both Rotten Tomatoes scores.

OMDb only has the critic score (the Tomatometer), and often has none for TV.
MDBList also has the audience score (the Popcornmeter).

As in omdb.py, the internet call (MdblistClient) is kept apart from the code
that reads the answer (parse_rt_scores), so tests need no internet or key.
"""

import json
import time
import urllib.error
import urllib.request

MDBLIST_URL = "https://api.mdblist.com/tmdb/{media}/{tmdb_id}?apikey={key}"

# MDBList calls a TV series a "show"; this app says "tv".
MEDIA_NAMES = {"tv": "show", "movie": "movie"}

CRITIC_SOURCE = "tomatoes"
# MDBList has used more than one name for the audience score, so accept all.
AUDIENCE_SOURCES = ("popcorn", "tomatoesaudience", "audience")


class MdblistStopped(Exception):
    """No point asking again tonight: the daily limit is used up or the key is wrong."""


class MdblistUnavailable(Exception):
    """This one lookup failed. The next title may still work."""


def parse_rt_scores(record):
    """Both Rotten Tomatoes scores from an MDBList answer, or None for each it lacks."""
    scores = {"critics": None, "audience": None}
    for rating in record.get("ratings") or []:
        source, score = rating.get("source"), rating.get("score")
        # MDBList can send 0 for "no score yet", so 0 is treated as missing.
        # Showing a made-up 0% would be worse than showing no score.
        if not isinstance(score, (int, float)) or not 0 < score <= 100:
            continue
        if source == CRITIC_SOURCE:
            scores["critics"] = round(score)
        elif source in AUDIENCE_SOURCES:
            scores["audience"] = round(score)
    return scores


class MdblistClient:
    def __init__(self, api_key, pause=0.4):
        self.api_key = api_key
        # MDBList also limits requests per five minutes, so don't rush.
        self.pause = pause

    def rt_scores(self, kind, tmdb_id):
        time.sleep(self.pause)
        url = MDBLIST_URL.format(media=MEDIA_NAMES[kind], tmdb_id=tmdb_id, key=self.api_key)
        # Some sites block Python's default name, so send a plain one.
        request = urllib.request.Request(url, headers={"User-Agent": "movie-scores/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                record = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return parse_rt_scores({})  # MDBList doesn't know this title.
            if error.code == 429:
                raise MdblistStopped("MDBList's request limit is reached. The rest wait for the next sync.") from None
            if error.code in (401, 403):
                raise MdblistStopped(f"MDBList refused the request ({error.code}). Check MDBLIST_API_KEY.") from None
            raise MdblistUnavailable(f"error {error.code}") from None
        except (OSError, ValueError) as error:
            raise MdblistUnavailable(type(error).__name__) from None
        # A limit or a problem can also arrive as a normal answer with a message.
        message = record.get("error") if isinstance(record, dict) else "unexpected answer"
        if message and "limit" in str(message).lower():
            raise MdblistStopped("MDBList's request limit is reached. The rest wait for the next sync.")
        if message:
            raise MdblistUnavailable(str(message))
        return parse_rt_scores(record)

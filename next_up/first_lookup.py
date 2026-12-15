"""Phase 1 script: look up one title and print its scores.

Run it:
    python -m next_up.first_lookup "Breaking Bad"
"""

import os
import sys

from next_up.omdb import extract_scores, fetch_title

LABELS = [
    ("IMDb", "imdb"),
    ("Rotten Tomatoes (critics)", "rotten_tomatoes"),
    ("Metacritic", "metacritic"),
]


def main():
    # The key comes from the environment, so it never appears in the code.
    api_key = os.environ.get("OMDB_API_KEY")
    if not api_key:
        print("Set OMDB_API_KEY first. See the README, section 'Try it'.")
        return 1

    title = " ".join(sys.argv[1:]) or "Breaking Bad"
    record = fetch_title(title, api_key)
    if record.get("Response") == "False":
        print(f"OMDb couldn't find '{title}': {record.get('Error')}")
        return 1

    scores = extract_scores(record)
    print(f"{record.get('Title')} ({record.get('Year')}, {record.get('Type')})")
    for label, key in LABELS:
        print(f"  {label}: {scores[key] or 'not listed'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

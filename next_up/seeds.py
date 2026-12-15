"""Seed titles that start the taste profile.

The first tap grid starts with these and the shows most like them.

Phase 2 learning task: add five titles you loved or hated. Each entry is a
dictionary (labeled values inside curly braces). Copy an existing line,
change the values, and keep the comma at the end.
"""

SEED_TITLES = [
    {"title": "Game of Thrones", "type": "series", "rating": "loved"},
    {"title": "House of the Dragon", "type": "series", "rating": "loved"},
    {"title": "A Knight of the Seven Kingdoms", "type": "series", "rating": "loved"},
    {"title": "Breaking Bad", "type": "series", "rating": "loved"},
    {"title": "Hard Knocks", "type": "series", "rating": "loved"},
    {"title": "Sunderland 'Til I Die", "type": "series", "rating": "loved"},
    {"title": "Quarterback", "type": "series", "rating": "loved"},
    {"title": "Receiver", "type": "series", "rating": "loved"},
]

VALID_RATINGS = {"loved", "liked", "meh", "bailed"}

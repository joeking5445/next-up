"""Seed titles that start the taste profile.

The app saves these as your first ratings, then fills the tap grid with
titles that people who liked them also liked.

YOUR CHANGE (phase 2): add five titles you loved or hated. Each entry is a
dictionary (labeled values inside curly braces). Copy an existing line,
change the values, and keep the comma at the end.

- "type" is "series" or "movie"
- "rating" is "loved", "liked", "meh" or "bailed"
- "year" is optional. It helps TMDB find the right title when a name is
  common (there is more than one show called "Receiver")
"""

SEED_TITLES = [
    {"title": "Game of Thrones", "type": "series", "rating": "loved", "year": 2011},
    {"title": "House of the Dragon", "type": "series", "rating": "loved", "year": 2022},
    {"title": "A Knight of the Seven Kingdoms", "type": "series", "rating": "loved", "year": 2026},
    {"title": "Breaking Bad", "type": "series", "rating": "loved", "year": 2008},
    {"title": "Hard Knocks", "type": "series", "rating": "loved", "year": 2001},
    {"title": "Sunderland 'Til I Die", "type": "series", "rating": "loved", "year": 2018},
    {"title": "Quarterback", "type": "series", "rating": "loved", "year": 2023},
    {"title": "Receiver", "type": "series", "rating": "loved", "year": 2024},
    {"title": "The Dark Knight", "type": "movie", "rating": "loved", "year": 2008},
    {"title": "Braveheart", "type": "movie", "rating": "loved", "year": 1995},
    {"title": "Garden State", "type": "movie", "rating": "loved", "year": 2004},
    {"title": "Project Hail Mary", "type": "movie", "rating": "loved", "year": 2026},
    {"title": "The Ballad of Wallis Island", "type": "movie", "rating": "loved", "year": 2025},
]

VALID_RATINGS = {"loved", "liked", "meh", "bailed"}

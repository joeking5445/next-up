"""Settings you can change.

Phase 3 learning task: MY_SERVICES decides which services the nightly sync
checks. Add or remove a service here and the rest of the app follows.
"""

REGION = "US"

MY_SERVICES = [
    "HBO Max",
    "Apple TV",
    "Netflix",
    "Peacock",
    "Prime Video",
]

# How many titles the tap grid shows in each round.
GRID_SIZE = 24

# How many of your loved and liked titles to ask TMDB about per round.
# More gives a wider mix but makes each round slower to load.
MAX_TASTE_DRIVERS = 12

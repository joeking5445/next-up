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

# How many of your loved and liked titles steer each round. When you have
# more than this, a different random set is picked each round.
MAX_TASTE_DRIVERS = 12

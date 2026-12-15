"""Settings you can change.

YOUR CHANGE (phase 3): MY_SERVICES decides which services the sync checks.
To add one, run `python -m next_up.services` to see each service's id, then
add a line here. To drop one, delete its line. Rerun the sync afterward.
"""

REGION = "US"

# Each service you pay for, with Watchmode's id for it.
MY_SERVICES = {
    "HBO Max": 387,
    "Apple TV": 371,
    "Netflix": 203,
    "Peacock": 389,
    "Prime Video": 26,
}

# How many titles the tap grid shows in each round.
GRID_SIZE = 24

# How many of your loved and liked titles steer each round. When you have
# more than this, a different random set is picked each round.
MAX_TASTE_DRIVERS = 12

# How many of the most popular titles to save from each service per sync.
# Each service costs one Watchmode request per sync, whatever this number is.
TITLES_PER_SERVICE = 100

# Most score lookups per sync. OMDb's free plan allows 1,000 a day, so this
# leaves room to run the sync more than once. Titles already scored are
# never looked up again.
SCORE_LOOKUPS_PER_SYNC = 400

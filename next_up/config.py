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

# YOUR CHANGE (phase 4a): how much each score counts toward a title's
# quality. Only their sizes compared to each other matter: 50, 30, 20 means
# Rotten Tomatoes counts most. Set one to 0 to ignore that score.
SCORE_WEIGHTS = {
    "rotten_tomatoes": 50,
    "imdb": 30,
    "metacritic": 20,
}

# How many picks to show.
PICKS_COUNT = 10

# Online app (phase 4b): how many picks per list and tap-grid titles the
# nightly job saves. Extra room means rating titles during the day never
# leaves the screens empty before the next night's run.
PICKS_STORED = 50
GRID_QUEUE_SIZE = 96

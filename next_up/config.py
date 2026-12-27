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
# 250 is the most Watchmode returns in one request.
# Each service costs one Watchmode request per sync, whatever this number is.
TITLES_PER_SERVICE = 250

# Most score lookups per sync. OMDb's free plan allows 1,000 a day, so this
# leaves room to run the sync more than once. Titles already scored are
# never looked up again.
SCORE_LOOKUPS_PER_SYNC = 400

# Both Rotten Tomatoes scores come from MDBList. Its free plan allows 1,000
# lookups a day, so this leaves a little room.
RT_LOOKUPS_PER_SYNC = 800

# YOUR CHANGE (both Rotten Tomatoes scores): how many days before a title's
# two scores are checked again. New releases often have no score at first, and
# scores move. A smaller number means fresher scores and more lookups. Below
# 3 or so, the lookups won't fit in the free plan.
RT_RECHECK_DAYS = 14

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
# The main list keeps more, so the Ask eval can check a "near surprise"
# (taste rank 50 to 150).
PICKS_STORED_ALL = 150
GRID_QUEUE_SIZE = 96

# YOUR CHANGE (phase 5c): the quick filter chips on Tonight's picks.
# Each chip matches a title if it has one of the genres, or a TMDB keyword
# containing one of the words. "exclude" genres knock a title out, which is
# how "Feel-good" skips crime and horror. To add a chip, copy one, give it a
# new key and label, and change the words. It shows up after the next
# nightly run.
QUICK_FILTERS = {
    "documentary": {
        "label": "Documentary",
        "genres": ["Documentary"],
    },
    "sports": {
        "label": "Sports",
        "keywords": ["sports", "sport", "football", "american football", "basketball", "soccer", "baseball",
                     "boxing", "nfl", "nba", "athlete", "olympics", "golf", "racing", "formula 1", "hockey"],
    },
    "music": {
        "label": "Music",
        "genres": ["Music"],
        "keywords": ["music", "musician", "concert", "band", "singer", "rock", "hip hop", "rapper", "jazz"],
    },
    "feel_good": {
        "label": "Feel-good",
        "genres": ["Comedy", "Family"],
        "keywords": ["feel-good", "feel good", "heartwarming", "uplifting", "wholesome"],
        "exclude": ["Crime", "Horror", "Thriller", "War"],
    },
}

# The taste profile: two dials, both set from the taste test
# (python -m next_up.evaluate, also printed by every nightly run).
# TASTE_STRENGTH: how quickly a title's profile score reaches its limit.
#   Lower means more titles get close to full marks.
# PROFILE_WEIGHT: how much the profile adds on top of the TMDB links,
#   from 0 (links only) to 1 (the profile can add as much as a loved link).
TASTE_STRENGTH = 5
PROFILE_WEIGHT = 0.25

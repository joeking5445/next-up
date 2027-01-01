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

# TMDB's ids for the same services, used to check where a One of a kind title
# streams. Some services have a second id for their plan with ads.
PROVIDER_IDS = {
    "HBO Max": [1899],
    "Apple TV": [350],
    "Netflix": [8, 1796],
    "Peacock": [386, 387],
    "Prime Video": [9, 2100],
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
# leaves room to run the sync more than once. The same lookup brings back
# a title's awards.
SCORE_LOOKUPS_PER_SYNC = 400

# YOUR CHANGE (awards): how many days before a title's awards, IMDb and
# Metacritic scores are checked again, so new wins show up. A smaller number
# finds them sooner and uses more lookups.
AWARDS_RECHECK_DAYS = 60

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

# YOUR CHANGE (phase 5c): the quick filter chips on the For you page.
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

# YOUR CHANGE (why I liked it): how much a reason you tap counts, compared to
# a word Next Up only noticed. 2 means tapping "heist" on one title counts
# like loving two more heist titles. 0 ignores your reasons.
REASON_BOOST = 2

# A word is offered as a reason only if at least this many titles on your
# services have it. Rarer words would have nothing to recommend.
REASON_MIN_TITLES = 3

# TMDB keywords that never make a useful reason: how a movie ends, where the
# story came from, viewers' moods, and subjects nobody should be asked if
# they "loved".
NOT_REASONS = {
    # production notes
    "aftercreditsstinger", "duringcreditsstinger", "sequel", "prequel", "remake", "reboot", "spin off",
    "woman director", "miniseries", "metrocolor", "3d animation", "live action and animation", "cliché",
    "flashback", "told in flashback", "interview", "archive footage", "usa", "life and career", "documentary",
    # moods and reactions
    "absurd", "admiring", "adoring", "affectation", "aggressive", "ambiguous", "ambivalent", "amused", "angry",
    "antagonistic", "anxious", "apathetic", "apologetic", "appreciative", "approving", "arrogant", "assertive",
    "audacious", "authoritarian", "awestruck", "baffled", "bewildered", "biting", "bitter", "blunt", "bold",
    "brisk", "callous", "calm", "candid", "captivating", "casual", "cautionary", "celebratory", "cheerful",
    "clinical", "comforting", "commanding", "compassionate", "complex", "complicated", "critical", "cruel",
    "curious", "cynical", "defiant", "depressed", "depressing", "desperate", "detached", "dignified",
    "disgusted", "disheartening", "distressing", "disturbed", "dramatic", "dreary", "earnest", "empathetic",
    "enchant", "enthusiastic", "euphoric", "excited", "exciting", "exhilarated", "exuberant", "factual",
    "familiar", "farcical", "foreboding", "frantic", "frightened", "frustrated", "gentle", "gloomy", "grand",
    "grim", "harsh", "hilarious", "hopeful", "horrified", "hostile", "informative", "intense", "intimate",
    "introspective", "irreverent", "joyful", "joyous", "loving", "malicious", "matter of fact", "mean spirited",
    "melodramatic", "mischievous", "ominous", "optimistic", "pathetic", "playful", "powerful", "pretentious",
    "provocative", "questioning", "reflective", "reminiscent", "ridiculous", "sarcastic", "sentimental",
    "serene", "serious", "shocking", "sincere", "sinister", "somber", "straightforward", "sympathetic",
    "tense", "thoughtful", "tragic", "unassuming", "understated", "vibrant", "wistful", "wonder", "zealous",
    # hard subjects
    "alcoholism", "bdsm", "brutality", "cancer", "child abuse", "child kidnapping", "corpse", "death",
    "death of father", "death of wife", "depression", "drug abuse", "drug addiction", "dying and death",
    "eroticism", "grief", "holocaust (shoah)", "incest", "loss of loved one", "mass murder", "masturbation",
    "nazi", "police brutality", "prostitute", "racism", "rape", "sadism", "sexual assault", "slavery",
    "suicide", "suicide attempt", "terminal illness", "torture", "trauma",
}

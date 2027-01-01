"""One of a kind: titles that don't feel like anything else, and why.

No score or keyword can tell you a show is unlike anything else. Searching
TMDB for "surreal" mostly finds anime and famous films. So this is a list
chosen by hand, grouped by the way each title breaks the usual rules.

The nightly job looks up every title, checks which of your services has it,
and adds the ones you can stream to the catalog. That way they get scores,
can be searched, and are ranked for your taste like everything else. Titles
that aren't on your services wait here and appear if they ever arrive.

JOE'S CHANGE: add a title that felt like nothing else. Copy a line, change
it, and keep the comma at the end. Each line is: the style (a key from
STYLES), "tv" or "movie", the title as TMDB spells it, the year it first
came out, and one sentence on what makes it special, without spoilers.
"""

import re
import urllib.error

from next_up import db
from next_up.config import MY_SERVICES, PROVIDER_IDS

# Each style is a chip under "One of a kind", in this order.
STYLES = {
    "everyday_magic": "Everyday magic",
    "knows": "Knows it's a story",
    "experiment": "Real life as an experiment",
    "own_rules": "Plays by its own rules",
    "craft": "Made like nothing else",
}

TITLES = [
    ("everyday_magic", "tv", "Small Prophets", 2026, "A lonely man grows tiny prophesying spirits in his garden shed, and the show treats it as gentle, everyday life."),
    ("everyday_magic", "movie", "Lars and the Real Girl", 2007, "A shy man introduces a life-size doll as his girlfriend, and the whole town kindly goes along with it."),
    ("everyday_magic", "movie", "Marcel the Shell with Shoes On", 2021, "A documentary about a one-inch talking shell, made as if he were really there."),
    ("everyday_magic", "movie", "Petite Maman", 2021, "A girl meets her own mother as a child in the woods. No effects, no explanation."),
    ("everyday_magic", "movie", "Big Fish", 2003, "A son tries to sort his father's tall tales from the truth, and the film shows you the tall tales."),
    ("everyday_magic", "movie", "Beasts of the Southern Wild", 2012, "A six-year-old narrates a flood in the bayou as if prehistoric beasts were on their way, and the film believes her."),
    ("everyday_magic", "movie", "A Ghost Story", 2017, "The ghost is a figure under a bedsheet with eyeholes, and you watch time pass with him."),
    ("everyday_magic", "movie", "Wings of Desire", 1987, "Angels in overcoats drift through Berlin, listening to what people are thinking."),
    ("everyday_magic", "tv", "Joe Pera Talks with You", 2018, "A soft-spoken choir teacher talks you through things like iron and breakfast as if nothing mattered more."),

    ("knows", "tv", "Interior Chinatown", 2024, "A waiter finds out he's a background character in a cop show, and tries to get a bigger part."),
    ("knows", "movie", "Stranger Than Fiction", 2006, "A tax man starts hearing the narrator of his own life, and she has plans for him."),
    ("knows", "movie", "Adaptation.", 2002, "A screenwriter can't crack a book about orchids, so he writes himself into the film you're watching."),
    ("knows", "movie", "The Truman Show", 1998, "A man's whole life is a TV show, and he's the only one who doesn't know."),
    ("knows", "movie", "Synecdoche, New York", 2008, "A theater director builds a life-size city in a warehouse, then casts someone to play himself."),
    ("knows", "movie", "One Cut of the Dead", 2017, "It starts as a scrappy zombie film shot in one take. Stay with it: the rest changes what you saw."),
    ("knows", "tv", "Kevin Can F**k Himself", 2021, "When her husband is in the room it's a bright sitcom with a laugh track. When he leaves, it's a bleak drama."),
    ("knows", "tv", "Fleabag", 2016, "She lets you in on everything with a glance at the camera, and that habit turns out to matter."),
    ("knows", "tv", "Community", 2009, "A sitcom that keeps turning into other things: an action movie, a video game, a stop-motion Christmas."),
    ("knows", "tv", "Garth Marenghi's Darkplace", 2004, "A lost 1980s hospital horror show, with its terrible star explaining his genius. All of it is invented."),
    ("knows", "tv", "American Vandal", 2017, "A true crime documentary, played completely straight, about who did the rude graffiti at a high school."),
    ("knows", "tv", "Documentary Now!", 2015, "Each episode fakes a different famous documentary, right down to the look of the film."),

    ("experiment", "tv", "The Rehearsal", 2022, "Nathan Fielder builds copies of people's real lives so they can practice hard moments. Then he steps in himself."),
    ("experiment", "tv", "Nathan for You", 2013, "Nathan Fielder gives real small businesses absurd advice with a straight face, and they try it."),
    ("experiment", "tv", "How To with John Wilson", 2020, "Street footage of New York, cut together into advice on things like scaffolding and small talk."),
    ("experiment", "tv", "Jury Duty", 2023, "Everyone at the trial is an actor except one juror, who has no idea."),
    ("experiment", "tv", "Paul T. Goldman", 2023, "A man plays himself in the story of the con he says ruined his life, and the director keeps asking questions."),
    ("experiment", "movie", "Dick Johnson Is Dead", 2020, "A filmmaker stages her father's death over and over, with his help, to get ready for losing him."),
    ("experiment", "movie", "Exit Through the Gift Shop", 2010, "A man sets out to film Banksy, and Banksy ends up making the film about him."),
    ("experiment", "movie", "The Act of Killing", 2012, "Men who led death squads are asked to reenact what they did in the style of their favorite movies. Hard to watch."),
    ("experiment", "movie", "Stories We Tell", 2012, "A director asks her whole family to tell the same family secret, and every version is different."),
    ("experiment", "movie", "Close-Up", 1990, "A man is on trial for pretending to be a famous director, and the real people play themselves."),
    ("experiment", "movie", "Bo Burnham: Inside", 2021, "One man, one room, no crew: a comedy special that becomes about being stuck making it."),

    ("own_rules", "movie", "Everything Everywhere All at Once", 2022, "A laundromat owner has to save the multiverse in the middle of a tax audit."),
    ("own_rules", "movie", "Being John Malkovich", 1999, "A small door in an office leads into the actor's head, 15 minutes at a time."),
    ("own_rules", "movie", "The Lobster", 2015, "Single people get 45 days to find a partner, or they're turned into an animal of their choice."),
    ("own_rules", "movie", "Swiss Army Man", 2016, "A stranded man befriends a dead body that turns out to be very useful. It's oddly moving."),
    ("own_rules", "movie", "Sorry to Bother You", 2018, "It starts as a call center comedy, and you won't guess where it goes."),
    ("own_rules", "movie", "Brazil", 1985, "A daydreaming clerk against a world run entirely by paperwork and bad plumbing."),
    ("own_rules", "movie", "Holy Motors", 2012, "One man rides around Paris in a limousine, stepping out to live a different life at each stop."),
    ("own_rules", "tv", "Twin Peaks", 1990, "A small-town murder mystery that runs on dreams, cherry pie and dread."),
    ("own_rules", "tv", "Atlanta", 2016, "A music comedy one week and close to a ghost story the next, with no warning."),
    ("own_rules", "tv", "The Leftovers", 2014, "Two percent of the world vanishes, and the show is about living without knowing why."),
    ("own_rules", "tv", "Mrs. Davis", 2023, "A nun takes on an all-knowing app by hunting for the Holy Grail, and it only gets stranger."),
    ("own_rules", "tv", "I'm a Virgo", 2023, "A 13-foot-tall teenager sees Oakland for the first time, filmed with giant props and tiny sets."),
    ("own_rules", "tv", "Los Espookys", 2019, "Friends who love horror stage fake hauntings for paying clients. Mostly in Spanish."),
    ("own_rules", "tv", "Scavengers Reign", 2023, "Shipwrecked on a planet where every plant and creature works like nothing on Earth."),
    ("own_rules", "tv", "The Curse", 2023, "Nathan Fielder and Emma Stone host a home makeover show, and something feels wrong the whole time."),

    ("craft", "movie", "Boyhood", 2014, "Filmed with the same cast over 12 years, so you watch the boy really grow up."),
    ("craft", "movie", "Loving Vincent", 2017, "Every frame is an oil painting, in van Gogh's own style."),
    ("craft", "movie", "Russian Ark", 2002, "One unbroken shot, over 80 minutes long, drifting through a palace and 300 years of history."),
    ("craft", "movie", "Victoria", 2015, "A night out in Berlin turns into a bank robbery, all in one real take of more than two hours."),
    ("craft", "tv", "Adolescence", 2025, "Each episode is one unbroken take, so there's never a cut to let you look away."),
    ("craft", "movie", "Flow", 2024, "A cat and a boatful of animals cross a flooded world without a single word."),
    ("craft", "movie", "Hundreds of Beavers", 2022, "A fur trapper against people in beaver suits, in a black and white film built like a live cartoon."),
    ("craft", "tv", "Undone", 2019, "Real actors, painted over, so time can bend in the middle of a scene."),
    ("craft", "movie", "Koyaanisqatsi", 1982, "No story and no dialogue, only the world speeding up to Philip Glass's music."),
    ("craft", "movie", "Searching", 2018, "A father looks for his missing daughter, and the whole film happens on screens."),
    ("craft", "movie", "Memento", 2000, "It runs backward, so you know as little as the man who can't make new memories."),
    ("craft", "movie", "They Shall Not Grow Old", 2018, "Real First World War footage, restored with color and sound until it feels like now."),
    ("craft", "movie", "Apollo 11", 2019, "The moon landing with no narrator and no new interviews, only what was filmed and recorded at the time."),
]


def plain(name):
    """ "Adaptation." and "adaptation" are the same title."""
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def best_match(found, title, year):
    """The search result that really is this title, or None.

    The name has to match and the year can be off by one, because a film's
    festival and release years often differ. A wrong film with our sentence
    under it would be worse than a missing one.
    """
    for result in found:
        if plain(result["title"]) == plain(title) and result["year"] and abs(int(result["year"]) - year) <= 1:
            return result
    return None


def services_of(provider_ids, services=MY_SERVICES):
    """Which of your services these TMDB provider ids belong to."""
    return [name for name in services if set(PROVIDER_IDS.get(name, [])) & set(provider_ids)]


def refresh(conn, client, titles=TITLES, log=print):
    """Find every title, and save the ones on your services.

    Runs during the sync, before scores are looked up, so new titles are
    scored the same night. Trouble with one title is logged, and the rest go on.
    """
    saved, missing = [], []
    for style, kind, name, year, why in titles:
        try:
            title = best_match(client.search(name, kind, year), name, year)
            if not title:
                missing.append(name)
                continue
            key = (kind, title["tmdb_id"])
            providers = services_of(client.providers(*key))
            if providers:
                details = db.details_for(conn, [key]).get(key)
                if not details or details.get("keywords") is None:
                    details = client.details(*key)
                    if details:
                        db.save_details(conn, details)
                db.add_to_services(conn, {**title, "imdb_id": (details or {}).get("imdb_id")}, providers)
        except (urllib.error.URLError, TimeoutError) as problem:
            log(f"  One of a kind: couldn't check {name} ({problem})")
            continue
        # Also true when only Watchmode, which the sync just asked, has it.
        if db.on_services(conn, *key):
            saved.append({"kind": kind, "tmdb_id": title["tmdb_id"], "style": STYLES[style],
                          "style_position": list(STYLES).index(style), "why": why})
    db.save_one_of_a_kind(conn, saved)
    log(f"  One of a kind: {len(saved)} of {len(titles)} are on your services")
    if missing:
        log(f"  One of a kind: TMDB has no match for {', '.join(missing)}. Check the spelling and year.")
    return saved

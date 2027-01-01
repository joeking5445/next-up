# Next Up

**What to watch next, from the services you already pay for.**

Next Up recommends TV shows and movies that are streaming right now on my services, ranked by what critics and audiences think and by how well they match my taste. It can also find picks that work for two viewers at once.

One app, two jobs, on a laptop or a phone: **build my taste profile** and **get picks made for me**. Rating a pick after watching it feeds the same profile.

> Status: **Live, phase 9b.** Online behind a password and on my phone's home screen. Picks show genres and descriptions, can be filtered by mood, saved to My list, or dismissed with a reason. See the [plan](docs/plan.md).

---

## Why this exists

Finding something good to watch takes longer than it should. The ratings live on one site, availability on another, and none of them know what I like. When two people are choosing, it takes even longer.

I want one place that answers: *what's good, what's on my services, and what fits us right now?*

## How it will work

```
Build a taste profile by tapping  ->  nightly sync of what's on my services
      ->  add critic and audience scores  ->  rank by quality x taste match
      ->  show picks for me  ->  rate what I watched  ->  profile gets sharper
```

1. **Taste profile, no typing.** Tap every title you've watched from a grid, then rate each one: Loved, Liked, Meh or Bailed.
2. **What's on my services.** HBO Max, Apple TV, Netflix, Peacock and Prime Video, in the US. Includes new arrivals and titles that may be leaving.
3. **Scores.** Rotten Tomatoes, IMDb and Metacritic.
4. **Ranking.** A quality score multiplied by how closely a title matches the taste profile.
5. **Two-viewer mode.** Each viewer has a profile. Picks are ranked by the *lower* of the two match scores, so they suit both people, not just one.
6. **Feedback loop.** Rating what you watched improves the next round, and a weekly hit rate shows whether the picks are any good.

## Product decisions

- **Sync nightly, read locally.** The app never calls the data providers while you browse. A nightly job pulls only what changed and saves it. That keeps the app fast and inside free API limits.
- **Tap, don't type.** Building a profile should take about three minutes on a phone.
- **"May leave by," not "leaving on."** Streaming services renew deals at the last minute, so leaving dates are estimates and are labeled that way.
- **Measure it.** A weekly hit rate (did I like what it recommended?) is the test of whether the ranking works.
- **Keys stay secret.** API keys live in environment variables and GitHub or Cloudflare secrets, never in this repo.

## Try it (phase 1)

The first script looks up a title and prints its scores. It uses only Python's standard library, so there is nothing to install.

1. Get a free API key from [OMDb](https://www.omdbapi.com/apikey.aspx).
2. Open this repo in a GitHub Codespace (green **Code** button, then **Codespaces**). Or use Python 3.10+ on your own computer.
3. Set your key and run the script:

```bash
export OMDB_API_KEY=your-key-here
python -m next_up.first_lookup "Breaking Bad"
python -m next_up.first_lookup "Oppenheimer"
```

To keep the key in a Codespace without typing it each time, add it as a Codespaces secret named `OMDB_API_KEY` in your GitHub settings.

Run the tests:

```bash
python -m unittest discover -s tests -t . -v
```

## Build your taste profile (phase 2)

1. Get a free TMDB API key (themoviedb.org, then Settings, then API) and add it as a Codespaces secret named `TMDB_API_KEY`.
2. In your Codespace, run:

```bash
python -m next_up.app
```

3. Click **Open in Browser** on the pop-up for port 8000.
4. Tap every title you've watched, then rate each one: Loved, Liked, Meh or Bailed. Titles you don't tap are saved as not seen. Click **Next round** for more.

Your ratings are saved in a local database file, `next_up.db`, which stays out of the repo. Delete it to start over.

**Your change for this phase:** add five titles to `next_up/seeds.py`, restart the app, and see how the grid shifts.

## Sync your services (phase 3)

1. Get a free Watchmode API key at [api.watchmode.com](https://api.watchmode.com/) and add it as a Codespaces secret named `WATCHMODE_API_KEY`.
2. Check that the service ids are right (one Watchmode request):

```bash
python -m next_up.services
```

3. Run the sync:

```bash
python -m next_up.sync
```

It saves the 250 most popular titles on each service (the most Watchmode returns in one request), what's new or coming soon, and what may leave soon, then looks up scores for titles that don't have them yet. A sync uses about 7 Watchmode requests (the free plan allows 2,500 a month) and up to 400 OMDb lookups (the free plan allows 1,000 a day). Run it again to finish scoring if it stops early.

**Your change for this phase:** add or remove a service in `MY_SERVICES` in `next_up/config.py`, then rerun the sync.

## For you (phase 4a)

After a sync, start the app and open port 8000:

```bash
python -m next_up.app
```

The app opens on **For you**: the top 10 titles on your services, each with a reason ("Because you loved Breaking Bad") and its scores. Filter to shows or movies. Rate a pick after watching it, and that rating feeds the same taste profile as the tap grid. The menu floating at the bottom has four pages:

| Page | What it's for |
|---|---|
| **For you** | What fits you best right now, and Ask Next Up |
| **Explore** | Something different: **One of a kind**, or **Surprises** just outside your usual taste |
| **My list** | What you saved for later |
| **My taste** | Your taste web, what Next Up has learned about you, and **Rate titles** |

The sun or moon at the top of each page switches between light and dark. **Auto** follows your phone. The choice is saved on that device only.

To see the ranking with the math shown, in the terminal:

```bash
python -m next_up.picks          # or: python -m next_up.picks tv / movie
```

**How the ranking works.** Each title gets a *quality* score (Rotten Tomatoes, IMDb and Metacritic combined, with missing scores left out) and a *taste match* (how strongly your loved and liked titles point to it, from TMDB's "people who liked this also liked"). Final score = quality x (1 + taste match), so a perfect match doubles a title's score.

**Your change for this phase:** change `SCORE_WEIGHTS` in `next_up/config.py`, rerun `python -m next_up.picks`, and watch the order shift.

## Dismiss a pick, or save it for later (phase 5a)

Every pick has three buttons:

- **Save to My list.** Moves it to the **My list** tab, so you can keep browsing. My list shows where each title streams and warns you if it may leave soon. Rate it after watching and it comes off the list.
- **Watched it.** One-tap rating, which feeds your taste profile.
- **Not for me.** Asks why: **Not interested** (gone for good), **Not now** (hidden for a week), or **Already watched it** (rate it instead).

## Descriptions, details and Not my genre (phase 5b)

- **Each pick shows its genres and a short description**, with an inline **more** link. Tapping **more**, the poster or the name opens a details sheet: the full description, length, scores, a **Watch trailer** button and an **IMDb page** link.
- **Not my genre** is the first choice under Not for me. Tap the genres that are wrong for you. Titles in those genres rank at **half their score** from the next morning. They're not banned, so a great one can still get through. Undo a genre in **My taste**.
- **Tapped it by accident?** Every step under Not for me has a **Back** button that saves nothing. After you've dismissed a pick, **Undo** on the same card brings it back and takes back the genres you just turned down. Genres you'd turned down earlier stay that way.
- Details come from TMDB. The nightly job looks each title up once and saves it.

## Both Rotten Tomatoes scores

Every card, for movies and shows, has two Rotten Tomatoes scores: **RT critics** (the Tomatometer) and **RT audience** (the Popcornmeter). If one doesn't exist, the line says "no score." If the app hasn't looked yet, it says "not checked yet." It never guesses. IMDb and Metacritic are one tap away, in the details sheet.

OMDb only has the critic score, so both come from [MDBList](https://mdblist.com/), which also fills in critic scores OMDb is missing. The audience score is for you to read. It doesn't change the ranking.

**Set it up:** make a free MDBList account, copy the API key from its Preferences page, and save it as a GitHub Actions secret named `MDBLIST_API_KEY`. Then run **Nightly**. Your current picks and My list are looked up first. The free plan allows 1,000 lookups a day and each run uses up to 800, so the whole catalog takes about two nights.

**Your change for this phase:** `RT_RECHECK_DAYS` in `next_up/config.py` sets how often scores are checked again.

## Awards

If a title won a big award, the card says so right after the Rotten Tomatoes scores: "Won 4 Oscars." Tapping **more** shows the whole summary, including nominations and smaller awards.

The summary comes from OMDb, in the same lookup as the scores, so there's no new key. OMDb names only a title's biggest award and counts the rest. Awards don't change the ranking.

Your current picks and My list are looked up first. At up to 400 lookups a night, the whole catalog takes a few nights.

**Your change for this feature:** `AWARDS_RECHECK_DAYS` in `next_up/config.py` sets how often awards are checked again.

## Quick filters (phase 5c)

Under All, Shows and Movies is a row of chips: **Anything**, **Documentary**, **Sports**, **Music** and **Feel-good**. Each chip shows the best picks of that kind, ranked the same way as always.

A title fits a chip if it has one of the chip's genres, or a TMDB keyword with one of the chip's words in it. "Feel-good" also skips anything tagged Crime, Horror, Thriller or War.

**Your change for this phase:** the chips are defined in `QUICK_FILTERS` in `next_up/config.py`. Add one (say, "True crime" or "Space"), and it appears on your phone after the next nightly run.

## One of a kind

Some titles don't feel like anything else. **One of a kind**, on the **Explore** page, collects them, and each card says what makes it special. A second row of chips lets you explore by style:

| Style | For example |
|---|---|
| Everyday magic | Small Prophets |
| Knows it's a story | Interior Chinatown |
| Real life as an experiment | The Rehearsal |
| Plays by its own rules | Being John Malkovich |
| Made like nothing else | Boyhood |

- **The list is chosen by hand**, in `next_up/one_of_a_kind.py`, because no score or keyword can spot this. The order is still yours: same ranking as every other pick.
- **Only what you can stream.** Each night the job checks every title on TMDB (its streaming data comes from JustWatch). Titles on your services join the catalog, so search and Ask Next Up can find them too, even when they're not popular enough for the nightly top 250. The rest wait, and appear if they ever arrive.
- **Saved titles stay** and say "On My list." Rated and dismissed ones go.

**Your change for this phase:** add a title that felt like nothing else to `TITLES` in `next_up/one_of_a_kind.py`, with your own sentence on why.

## Smarter taste (phase 7a)

The ranking now learns a **taste profile** from everything you've rated:

- Each genre and TMDB keyword gets a score from the titles it appears in: **loved +2, liked +1, meh -1, bailed -2**, divided by how often it's been seen plus 2, so one title can't make a keyword look like a passion.
- **Rare keywords count more** than common ones. "nfl" says more about a title than "based on novel or book."
- A title's taste score is the sum of its features, squashed into -1 to 1.

The taste boost is now the stronger of two signals: the TMDB "people who liked this also liked" links, and the profile. A title the profile thinks you'd dislike can drop to half its score. New reasons appear, like "Fits your taste for nfl and documentary."

**Does it work? A taste test.** `python -m next_up.evaluate` hides a quarter of the titles you loved, builds your taste from the rest, then checks how many hidden favorites the old and new rankings put in the top 20 out of everything on your services. It averages five random splits. The nightly job prints the result every night.

**Your change for this phase:** read the taste test, then set `TASTE_STRENGTH` in `next_up/config.py` to the strength it marks as best.

## Why I liked it

After you rate something **Loved** or **Liked**, Next Up asks "What did you love about it?" It's optional, and the rating is already saved, so you can just scroll on.

- **Tap a suggestion.** They come from the title's own sub-genres and keywords, such as "space opera" or "sports documentary."
- **Or type your own.** Matches appear as you type. A typo gets a "Did you mean," and only the word you tap is saved. A word that matches nothing on your services isn't saved at all.
- **Add reasons to titles you rated before.** In **My taste**, tap any title. Highlighted ones already have reasons.
- **Tapped the wrong rating?** **Back** takes the rating back, returns the title to My list if it was there, and shows the rating buttons again.
- **Changed your mind?** **My taste** lists what you said you like, with **remove** next to each.

**How it changes your picks:** loving a title teaches Next Up a little about every one of its keywords. A reason says which one mattered, so it counts like loving two more titles with that word. It starts the next morning, and picks say "you said you like space opera." It's a nudge: the whole taste profile adds at most a quarter to a title's score, so reasons can't bury everything else.

The nightly job builds the list of words. Until it has run once, the question doesn't appear.

**Your change for this phase:** `REASON_BOOST` in `next_up/config.py` sets how much a reason counts.

## My taste web

**My taste** draws your taste with you in the middle and themes on four rings. The closer a theme is, the more you like it.

| Ring | What's on it |
|---|---|
| Strongest | Nearly everything you rated here is Loved or Liked, and you've rated several |
| Like | You usually like these, or named them yourself as a reason |
| Less interested | Mixed ratings, genres you marked "Not my genre", and ones you tap "Not interested" on at least twice as often as you like them |
| Could explore | Green. Your services have at least 10 titles, you've rated two or fewer, and you haven't been passing on them |

- **Bigger circle:** you've rated more titles with that theme.
- **Solid line:** the same titles of yours have both themes. **Dotted line:** you've hardly rated that theme, so the line shows what it's found with on your services.
- **Tap a circle** to light up its connections and list its titles. Tap a title to say what you liked about it, and the web redraws with your answer.
- **Tap a green circle** for three titles to start with: the ones critics and audiences both rate highest on your services. If a whole genre isn't for you, say so there. It moves to Less interested, and ranks at half its score from the next morning. **Bring it back** undoes that.

A theme's ring comes from its average rating (loved 2, liked 1, meh -1, bailed -2, and reasons count extra), pulled toward zero when there are only a few titles. That's the same formula the ranking uses. If a ring is full, themes you've rated most, rare ones and ones you named go first. The web only exists on the live website, and reads your ratings each time you open it.

**Your change for this phase:** `MOST_PER_RING` in `worker/src/web.js` sets how many circles each ring can hold.

## Ask Claude about Next Up (phase 8)

Next Up is also a **connector for the Claude app**, a small MCP server inside the website. Ask Claude on your phone, "what should I watch tonight, maybe a music doc?", and Claude reads your picks, your taste and what's streaming through these tools:

| Tool | What it does |
|---|---|
| `get_tonights_picks` | Your ranked picks, optionally shows or movies only, or one quick filter, including One of a kind |
| `search_catalog` | Searches everything on your services by title, genres, keywords and description, with filters for service, release year and movie length |
| `get_surprises` | Titles just outside your usual taste (taste rank 50 to 150) that critics love |
| `get_my_taste` | What you loved, liked, found meh or bailed on, and genres you turned down |
| `get_my_list` | Your saved titles |
| `save_to_my_list` | Saves a title (only when you ask) |
| `rate_title` | Rates a title you watched (only when you ask) |

It uses your Claude plan, not the Claude API, so there's no extra bill.

**How it's protected:** the connector lives at a private address, `/mcp/` followed by a long secret code (the `MCP_TOKEN` secret). A wrong or missing code gets the same "not found" as any other address. Anyone with the full address can use the tools, so keep it private like a password.

**Set it up:**

1. Make a long random code, at least 32 letters and numbers (a password manager's generator works well). Save it as a GitHub Actions secret named `MCP_TOKEN`.
2. Run **Deploy website** from the Actions tab.
3. In Claude: **Customize**, then **Connectors**, then **Add custom connector**. Name: `Next Up`. URL: `https://<your app address>/mcp/<your code>`. Authentication: **No sign-in**.
4. Ask Claude what to watch.

## Ask Next Up (phase 9a)

At the top of For you, type what you're in the mood for: "a feel-good movie under 2 hours" or "something like Ted Lasso." Claude searches your catalog with the connector's read-only tools and suggests up to 3 titles, each with a line on why it fits you.

- **It uses the Claude API**, which is billed separately from a Claude plan, with prepaid credit. It runs on Haiku, Claude's cheapest model, at roughly a few hundredths of a cent per question. Each answer shows what it cost.
- **It can't make things up.** Only titles a tool actually returned are shown.
- **It only reads.** Asking never saves or rates anything.
- **Set it up:** buy a small amount of API credit in the Claude Console, create an API key, and save it as the GitHub Actions secret `ANTHROPIC_API_KEY`. Then run **Deploy website**.

## The Ask eval (phase 9b)

An eval is a repeatable test for an AI feature: fixed questions, a rule for grading each answer, and a score you compare after every change. The Ask eval asks the 10 questions in `worker/eval/questions.json` and grades each answer three ways:

1. **Rules every answer must pass** (code): 1 to 3 titles, on your services, not already rated, well reviewed.
2. **The question's own checks** (code): for "a movie under 90 minutes," only movies, each 90 minutes or less.
3. **An AI judge** (LLM-as-a-judge): Claude Sonnet reads the answer and scores it 1 to 5 against the definition of a good answer. Pass at 4.

**Run it:** on the Actions tab, open **Ask eval**, press **Run workflow**, and pick Haiku or Sonnet. The score card appears on the run's page. It reads the live database, costs a few cents, and changes nothing.

Next: **microgenres**.

## Use it online (phase 4b)

The online version has three parts:

- **A Cloudflare Worker** (`worker/`) serves the same page behind a password and saves every tap right away.
- **A Cloudflare D1 database** holds ratings, the catalog, ranked picks and tap-grid titles.
- **A nightly GitHub Actions job** (`python -m next_up.nightly`) syncs services, ranks picks and prepares the tap grid, then saves the results to D1. Run it on demand from the **Actions** tab.

A new rating hides that title right away; the order of picks is recalculated overnight. Setup steps are in the [go-live checklist](docs/phase-4b-plan.md#go-live-checklist).

## Stack

| Layer | Choice | Why |
|---|---|---|
| Data jobs and scoring | Python (standard library) | Easy to read, and the main language for data and AI work |
| Availability, new and leaving | Watchmode API | Covers new releases, leaving dates and daily change feeds |
| Taste data and posters | TMDB API | Genres, keywords, similar titles |
| Scores and awards | OMDb API | Rotten Tomatoes critics, IMDb, Metacritic and an awards summary in one call |
| Both Rotten Tomatoes scores | MDBList API | Has the audience score, which OMDb doesn't |
| Local database | SQLite (built into Python) | Same engine as Cloudflare D1, so the data moves over as is |
| Website and database | Cloudflare Workers (JavaScript) and D1 | Free tier, works on laptop and phone, ranking stays in Python |
| Automation and tests | GitHub Actions | Tests on every push, and the nightly job that updates the online app |

## Roadmap

- [x] **Phase 1** Setup: repo, secrets, first score lookup, tests
- [x] **Phase 2** Taste builder: tap grid and ratings, saved
- [x] **Phase 3** Catalog sync: nightly new, leaving and scores for my services
- [x] **Phase 4a** Tonight's picks, working in a Codespace
- [x] **Phase 4b** Both screens online behind a password, with the sync running nightly
- [x] **Phase 5a** Dismiss a pick with a reason, My list, app icon
- [x] **Phase 5b** Descriptions, details sheet, Not my genre
- [x] **Phase 5c** Quick filters: Documentary, Sports, Music, Feel-good
- [x] **Phase 7a** Smarter taste: a genre and keyword taste profile, negative signals, and a taste test
- [ ] **Phase 7b** Microgenres, with a For you chip row
- [x] **Why I liked it** Say what you loved about a title, with suggestions and typo checks
- [x] **Phase 8** A Next Up connector for the Claude app: ask Claude what to watch
- [x] **Phase 9a** Ask Next Up: type what you're in the mood for
- [x] **Phase 9b** The Ask eval: 10 test questions, code checks and an AI judge
- [ ] **Later** Weekly hit rate, two-viewer mode

## How this is built

I'm a product leader learning to build. An AI coding agent (Claude) writes most of the code; I set the goals, make the product decisions, and review and merge every change. Each phase has a small piece I change myself so I understand what it does. Every change lands as a pull request with a plain-English summary, so the history reads as the story of how the product was built.

## Data credits

Titles and posters from [TMDB](https://www.themoviedb.org/). Score and awards data from [OMDb](https://www.omdbapi.com/) and [MDBList](https://mdblist.com/). Streaming data from [Watchmode](https://api.watchmode.com/) and, through TMDB, [JustWatch](https://www.justwatch.com/). This product uses the TMDB API but is not endorsed or certified by TMDB.

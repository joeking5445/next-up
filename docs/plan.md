# Build plan

**The goal: one app, two jobs, on laptop and phone.** Build my taste profile, and get tonight's picks. Both live in the deployed app and share one database, so a rating on the phone shows up on the laptop. Rating a pick after watching it feeds the same profile.

Five phases. Each one ships as its own pull request and includes one small change I make myself, so I understand what the code does.

| Phase | What ships | My change | What I can explain afterward |
|---|---|---|---|
| 1. Setup | Repo, secrets guard, first score lookup, tests | Get the API keys, store them as secrets, run the lookup | What an API key is and why it never goes in a public repo |
| 2. Taste builder | Tap grid and ratings, saved | Add five titles to `next_up/seeds.py` | Where ratings are saved and what one looks like |
| 3. Catalog sync | Popular, new and leaving titles for my services, with scores. Run by hand for now | Add or remove a service in `MY_SERVICES` | Why the app saves a copy instead of asking live every time |
| 4a. Tonight's picks | Ranked picks with reasons, next to the taste builder, in the Codespace | Change `SCORE_WEIGHTS` and watch the ranking move | The ranking formula in one sentence |
| 4b. Go live | Both screens online behind a password, sync running nightly | Set the password and check it on his phone | Where each part runs, and why |
| 5a. Dismiss and My list | Not interested, Not tonight, Already watched, a My list tab, app icon | Use it for a week and say what's missing | Why website choices are copied down but never up |
| 5b. Details and Not my genre | Genres and descriptions on each pick, a details sheet with trailer and IMDb links, a turned-down genre counts half | Pick the genres that are wrong for him | How a penalty changes the ranking |
| 5c. Quick filters | Documentary, Sports, Music and Feel-good chips on Tonight's picks | Add or change a chip in `QUICK_FILTERS` | How genres and keywords become filters |
| 7a. Smarter taste | A taste profile from genres and keywords, meh and bailed push titles down, a hide-and-seek taste test | Set `TASTE_STRENGTH` from the taste test | Why the test hides favorites, and why it shuffles before ranking |
| 7b. Microgenres | Sports documentary, high fantasy, crime documentary and more, with a For you chip row | Edit the microgenre list | How genres and keywords combine |
| 8. Claude connector | Next Up as a connector for the Claude app: picks, search, taste, My list, save and rate | Set up the connector and ask Claude what to watch | What MCP is, and how a secret address protects it |
| 9a. Ask Next Up | Type a mood, Claude picks from your catalog with the read-only tools | Change MOST_TITLES in worker/src/ask.js | What an API call costs, and how tool use works |
| 9b. Ask Next Up eval | A fixed set of test questions to measure answers | Add a test question | Evals for AI answers |
| Later | Weekly hit rate (a small eval), two-viewer mode | Read the hit rate and decide one change | How he knows the picks are good |

## Open questions

- Does OMDb have Rotten Tomatoes scores for enough TV series? Breaking Bad has one (96%). The phase 3 sync report shows how many titles on each service have one.
- Is the Rotten Tomatoes audience score worth a paid source? Answered: MDBList has it on a free plan.
- Watchmode's free plan: 2,500 requests a month, and only the next 10 departures for "may leave soon" (paid plans get the full calendar).

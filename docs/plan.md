# Build plan

Five phases. Each one ships as its own pull request and includes one small change I make myself, so I understand what the code does.

| Phase | What ships | My change | What I can explain afterward |
|---|---|---|---|
| 1. Setup | Repo, secrets guard, first score lookup, tests | Get the API keys, store them as secrets, run the lookup | What an API key is and why it never goes in a public repo |
| 2. Taste builder | Tap grid and ratings, saved | Add five titles to `next_up/seeds.py` | Where ratings are saved and what one looks like |
| 3. Catalog sync | Nightly new, leaving and scores for my services | Change `MY_SERVICES` or the sync time | Why the app syncs nightly instead of asking live |
| 4. Picks and deploy | Ranked picks, live behind a password | Change the scoring weights and watch the ranking move | The ranking formula in one sentence |
| 5. Feedback | Ratings after watching, weekly hit rate, two-viewer mode | Read the hit rate and decide one change | How I know whether the picks are good |

## Open questions

- Does OMDb have Rotten Tomatoes scores for enough TV series? Phase 1 checks this. If not, we look for another source for TV critic scores.
- Is the Rotten Tomatoes audience score worth a paid source?
- Watchmode's real free limit, confirmed at signup.

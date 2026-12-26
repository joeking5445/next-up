# Phase 4b plan: Next Up on my phone and laptop

**Status:** approved December 15, 2026. Picks updating overnight is fine.

- **4b-1 (cloud database and nightly job):** built. `next_up/cloud.py`, `next_up/nightly.py`, `.github/workflows/nightly.yml`. Until Cloudflare is set up, the nightly run finishes quietly without doing anything.
- **4b-2 (the website):** built. `worker/` (the Worker, its tests and settings), `.github/workflows/deploy.yml`, and `next_up/upload_ratings.py` for the one-time ratings copy. Tested locally with Cloudflare's own tools against a local D1 database.
- **Next:** the setup steps below, one at a time.

## The goal

Open Next Up from anywhere, on a phone or a laptop, behind a password. Both tabs work: **Tonight's picks** and **Build my taste**. No Codespace needed.

## How it will work

Three parts, each doing one job:

```
Every night (GitHub Actions, Python)          All day (Cloudflare)
-----------------------------------          ----------------------------------
1. Copy ratings down from the cloud    <---  Cloudflare D1 database
2. Sync services, look up scores              (ratings, catalog, picks, grid)
3. Rank picks, prepare tap-grid titles        ^
4. Copy results up to the cloud        --->   |
                                              Cloudflare Worker (the website)
                                              - shows picks and the tap grid
                                              - saves every tap right away
                                              - asks for a password
```

### 1. The database moves to Cloudflare D1

D1 uses SQLite, the same engine as the file in my Codespace, so the tables move over as they are. It holds my ratings, the catalog, tonight's ranked picks and the next tap-grid titles.

### 2. The "brain" runs nightly in Python, on GitHub Actions

A scheduled job runs every night (and any time I press **Run workflow** in GitHub's Actions tab, which works from a phone):

1. Copy my latest ratings down from D1 into a temporary SQLite file.
2. Run the same sync as today: popular, new and leaving titles, plus scores.
3. Rank picks (all, shows only, movies only) and prepare the next rounds of tap-grid titles, using the same Python code as phase 4a.
4. Copy the results back up to D1.

Copying down, running and copying up means the existing Python code is reused almost unchanged.

### 3. The website is a small Cloudflare Worker

A Worker is a small program that runs on Cloudflare's network. It serves the same page I use today and does three simple things:

- Shows tonight's picks and the tap grid, read from D1.
- Saves every rating to D1 right away, and hides anything I've rated.
- Asks for a password before showing anything.

The Worker is written in JavaScript, because that's what Workers run best. It holds no ranking logic, so the part I'm learning stays in Python.

## The one tradeoff

**A new rating changes the order of my picks the next morning, not instantly.** Anything I rate disappears from my picks right away, but the ranking itself is recalculated overnight. If that feels slow, I can press **Run workflow** to recalculate on demand, and a later phase could make it instant.

## What I'll need to do (at my laptop, one step at a time)

1. **Approve creating the database.** Claude can create the D1 database through my Cloudflare connection once I say yes.
2. **Create a Cloudflare API token** with permission to edit Workers and D1, and save it as a GitHub Actions secret. Claude never sees it.
3. **Add my API keys as GitHub Actions secrets** (OMDb, TMDB, Watchmode). Codespaces secrets and Actions secrets are kept separately, so they need adding once more.
4. **Choose the app's password**, saved as a Cloudflare secret.
5. **Copy my existing ratings up** from my Codespace, so nothing is lost. This comes with 4b-2, through the website itself, so the Codespace never needs the Cloudflare token.
6. **Open the web address on my phone** and add it to my home screen.

## How it ships

Two pull requests, each small enough to review in 15 minutes:

- **4b-1: Cloud database and nightly job.** The D1 tables, the copy down and copy up code, the nightly workflow and the one-time ratings upload.
- **4b-2: The website.** The Worker, the password, and automatic deploys whenever `main` changes.

## Cost

Everything stays on free plans: Cloudflare's free tier for Workers and D1, GitHub Actions minutes for a public repo, and the free API plans already in use. The nightly job uses about 7 Watchmode requests (of 2,500 a month) and a small number of OMDb lookups, because scored titles are never looked up twice.

## My hands-on change for 4b

Set the password, then open the app on my phone and check that both tabs work. Afterward I should be able to explain where each part runs (GitHub, Cloudflare, my phone) and why.

## Secrets the nightly job reads (GitHub Actions secrets)

| Name | What it is |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | My Cloudflare account id (not secret, but kept with the others) |
| `CLOUDFLARE_API_TOKEN` | A token allowed to edit D1 (and Workers, for 4b-2) |
| `D1_DATABASE_ID` | The id of the `next-up` D1 database |
| `OMDB_API_KEY`, `TMDB_API_KEY`, `WATCHMODE_API_KEY` | The same keys as in Codespaces |
| `MDBLIST_API_KEY` | A free key from MDBList, for both Rotten Tomatoes scores. Optional: without it, audience scores say "not checked yet" |
| `APP_PASSWORD` | The password for the website. The deploy workflow passes it to Cloudflare |

The deploy workflow also reads `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` and `D1_DATABASE_ID`. Until `CLOUDFLARE_API_TOKEN` exists, both workflows finish quietly without doing anything.

## Go-live checklist

1. Create the `next-up` D1 database (Claude can do this through my Cloudflare connection, with my OK).
2. Create a Cloudflare API token that can edit Workers and D1.
3. Add the GitHub Actions secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `D1_DATABASE_ID`, `APP_PASSWORD`, `OMDB_API_KEY`, `TMDB_API_KEY`, `WATCHMODE_API_KEY`.
4. Run **Deploy website**, then **Nightly**, from the Actions tab.
5. In the Codespace: `python -m next_up.upload_ratings https://next-up.MY-SUBDOMAIN.workers.dev`
6. Open the address on my phone, sign in, and add it to my home screen.

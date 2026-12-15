# Phase 4b plan: Next Up on my phone and laptop

**Status:** proposed. Merging the pull request that adds this file means the plan is approved.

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
5. **Copy my existing ratings up** with one command in my Codespace, so nothing is lost.
6. **Open the web address on my phone** and add it to my home screen.

## How it ships

Two pull requests, each small enough to review in 15 minutes:

- **4b-1: Cloud database and nightly job.** The D1 tables, the copy down and copy up code, the nightly workflow and the one-time ratings upload.
- **4b-2: The website.** The Worker, the password, and automatic deploys whenever `main` changes.

## Cost

Everything stays on free plans: Cloudflare's free tier for Workers and D1, GitHub Actions minutes for a public repo, and the free API plans already in use. The nightly job uses about 7 Watchmode requests (of 2,500 a month) and a small number of OMDb lookups, because scored titles are never looked up twice.

## My hands-on change for 4b

Set the password, then open the app on my phone and check that both tabs work. Afterward I should be able to explain where each part runs (GitHub, Cloudflare, my phone) and why.

# Working agreement for the AI coding agent

This repo is built by Claude with Joe as product owner and reviewer. Joe is a product leader learning to read and change code. Follow these rules.

## How to work

- One phase or feature per pull request. Keep each one small enough to review in 15 minutes.
- Every pull request gets a plain-English summary: what changed, why, and what Joe should try.
- Explain new code in plain language as it's built. Assume no prior coding knowledge, but don't over-explain.
- Leave one small, clearly marked change for Joe to make himself in each phase.
- Joe merges. Never merge on his behalf.

## Code rules

- Python for data jobs and scoring. Standard library first; add a package only when it clearly earns its place.
- Write tests for logic that can break. Tests must not call real APIs.
- Short comments that explain *why*, not *what*.

## Hard rules

- Never commit API keys, passwords or tokens. Keys come from environment variables or secrets.
- Never use em dashes or en dashes in any file, comment, commit message or pull request text. Use a period, comma, colon or parentheses.
- No personal or family details in this public repo. The second viewer is described only as "a second viewer."
- No content from Joe's work or other personal projects.

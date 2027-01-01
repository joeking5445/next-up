// The Next Up website, running as a Cloudflare Worker.
//
// It shows the same page as the Codespace app (next_up/static/index.html)
// and answers the same four questions, reading from the D1 database that
// the nightly job fills:
//   GET  /api/picks    tonight's picks, minus anything you've rated since
//   GET  /api/surprises  titles just outside your usual taste, different each time
//   GET  /api/filters  the quick filter chips
//   GET  /api/grid     the next tap-grid titles, minus anything answered
//   GET  /api/profile  your rating counts and the titles steering picks
//   POST /api/ratings  save ratings right away
//   POST /api/ratings/undo  take one back
//   POST /api/dismiss  "not interested" or "not tonight" on a pick
//   POST /api/dismiss/undo  take that back
//   GET/POST /api/reasons, POST /api/reasons/remove  what you liked about a title
//   GET  /api/taste-web  the themes in your taste and the titles behind them
//   GET  /api/taste-web/titles  where to start with a theme you could explore
//   POST /api/genres/add, /api/genres/remove  turn a genre down, or take that back
//   GET  /api/words    every word you can give as a reason
//   GET/POST /api/watchlist, POST /api/watchlist/remove  My list
// Everything sits behind a password (the APP_PASSWORD secret), except the
// Claude connector at /mcp/<code>, which needs the MCP_TOKEN secret instead.

import PAGE from "../../next_up/static/index.html";
import TOUCH_ICON from "../../next_up/static/apple-touch-icon.png";
import ICON_192 from "../../next_up/static/icon-192.png";
import ICON_512 from "../../next_up/static/icon-512.png";
import MANIFEST from "../../next_up/static/manifest.webmanifest";
import {
  isAuthorized, safeEqual, sessionToken, validateDismissal, validateRatings, validateTitle,
  validateKey, validateRatingUndo, validateReasons, validateUndo,
} from "./logic.js";
import {
  PICKS_SHOWN, VIEWER, beforeRating, dismissTitle, filters, grid, picks, profile, reasonsFor, saveReasons, saveTitle,
  surprises, tasteWords, undoDismissal, undoRating, watchlist,
} from "./data.js";
import { starters, tasteWeb } from "./web.js";
import { handleMcp } from "./mcp.js";
import { ask, validateQuestion } from "./ask.js";


// Files anyone can load, even before signing in: the icon and app details,
// so a phone can show the icon when it's added to the home screen.
const PUBLIC_FILES = {
  "/apple-touch-icon.png": [TOUCH_ICON, "image/png"],
  "/icon-192.png": [ICON_192, "image/png"],
  "/icon-512.png": [ICON_512, "image/png"],
  "/manifest.webmanifest": [MANIFEST, "application/manifest+json"],
};

const ONE_YEAR = 60 * 60 * 24 * 365;

export default {
  async fetch(request, env) {
    if (!env.APP_PASSWORD) {
      return new Response("APP_PASSWORD isn't set. See docs/phase-4b-plan.md.", { status: 500 });
    }
    const url = new URL(request.url);

    if (PUBLIC_FILES[url.pathname]) {
      const [body, type] = PUBLIC_FILES[url.pathname];
      return new Response(body, { headers: { "Content-Type": type, "Cache-Control": "public, max-age=86400" } });
    }
    // The Claude connector: /mcp/<the MCP_TOKEN secret>. A wrong or missing
    // code looks like any other unknown address.
    if (url.pathname.startsWith("/mcp/")) {
      const code = url.pathname.slice("/mcp/".length);
      if (!env.MCP_TOKEN || env.MCP_TOKEN.length < 24 || !safeEqual(code, env.MCP_TOKEN)) {
        return json({ error: "Not found" }, 404);
      }
      return handleMcp(request, env.DB);
    }
    // Claude checks these standard addresses to see whether a connector needs
    // a sign-in. Without this they redirected to the password page, which
    // looked like a broken sign-in setup, so Claude gave up.
    if (url.pathname.startsWith("/.well-known/")) {
      return json({ error: "Not found" }, 404);
    }
    if (url.pathname === "/login") {
      return request.method === "POST" ? signIn(request, env) : loginPage();
    }
    if (!(await isAuthorized(request, env.APP_PASSWORD))) {
      return url.pathname.startsWith("/api/")
        ? json({ error: "Please sign in again." }, 401)
        : Response.redirect(new URL("/login", url), 302);
    }

    try {
      if (url.pathname === "/" && request.method === "GET") return html(PAGE);
      if (url.pathname === "/api/picks") {
        return json(await picks(env.DB, url.searchParams.get("kind"), url.searchParams.get("filter")));
      }
      if (url.pathname === "/api/surprises") {
        const kind = url.searchParams.get("kind");
        return json({ picks: await surprises(env.DB, kind === "tv" || kind === "movie" ? kind : null, PICKS_SHOWN) });
      }
      if (url.pathname === "/api/filters") return json(await filters(env.DB));
      if (url.pathname === "/api/ask" && request.method === "POST") return askNextUp(request, env);
      if (url.pathname === "/api/grid") return json(await grid(env.DB));
      if (url.pathname === "/api/profile") return json(await profile(env.DB));
      if (url.pathname === "/api/ratings" && request.method === "POST") return saveRatings(request, env.DB);
      if (url.pathname === "/api/ratings/undo" && request.method === "POST") return takeBackRating(request, env.DB);
      if (url.pathname === "/api/dismiss" && request.method === "POST") return dismiss(request, env.DB);
      if (url.pathname === "/api/dismiss/undo" && request.method === "POST") return undoDismiss(request, env.DB);
      if (url.pathname === "/api/taste-web") return json(await tasteWeb(env.DB));
      if (url.pathname === "/api/taste-web/titles") return getStarters(url, env.DB);
      if (url.pathname === "/api/words") return json(await tasteWords(env.DB));
      if (url.pathname === "/api/reasons" && request.method === "GET") return getReasons(url, env.DB);
      if (url.pathname === "/api/reasons" && request.method === "POST") return setReasons(request, env.DB);
      if (url.pathname === "/api/reasons/remove" && request.method === "POST") return removeReason(request, env.DB);
      if (url.pathname === "/api/watchlist" && request.method === "GET") return json(await watchlist(env.DB));
      if (url.pathname === "/api/watchlist" && request.method === "POST") return addToWatchlist(request, env.DB);
      if (url.pathname === "/api/watchlist/remove" && request.method === "POST") return removeFromWatchlist(request, env.DB);
      if (url.pathname === "/api/genres/add" && request.method === "POST") return addGenre(request, env.DB);
      if (url.pathname === "/api/genres/remove" && request.method === "POST") return undoGenre(request, env.DB);
    } catch (error) {
      return json({ error: `Something went wrong: ${error.message}` }, 500);
    }
    return json({ error: "Not found" }, 404);
  },
};

// Ask Next Up: one question in, Claude's suggestions out (see ask.js).
async function askNextUp(request, env) {
  if (!env.ANTHROPIC_API_KEY) {
    return json({ error: "Ask Next Up isn't set up yet. It needs the ANTHROPIC_API_KEY secret." }, 503);
  }
  let question;
  try {
    question = validateQuestion((await request.json().catch(() => ({}))).question);
  } catch (error) {
    return json({ error: error.message }, 400);
  }
  try {
    return json(await ask(question, env.DB, env.ANTHROPIC_API_KEY));
  } catch (error) {
    return json({ error: error.message }, 502);
  }
}

async function saveRatings(request, db) {
  let items;
  try {
    items = validateRatings(await request.json());
  } catch (error) {
    return json({ error: error.message }, 400);
  }
  // Only a single rating has a Back button, so a whole round skips this.
  const before = items.length === 1 ? await beforeRating(db, items[0]) : undefined;
  const now = new Date().toISOString();
  const statements = [];
  for (const item of items) {
    statements.push(db.prepare(
      `INSERT INTO titles (kind, tmdb_id, title, year, poster_url) VALUES (?, ?, ?, ?, ?)
       ON CONFLICT (kind, tmdb_id) DO UPDATE SET title = excluded.title,
         year = COALESCE(excluded.year, titles.year), poster_url = COALESCE(excluded.poster_url, titles.poster_url)`,
    ).bind(item.kind, item.tmdb_id, item.title, item.year, item.poster_url));
    statements.push(db.prepare(
      "INSERT OR REPLACE INTO ratings (viewer, kind, tmdb_id, rating, rated_at) VALUES (?, ?, ?, ?, ?)",
    ).bind(VIEWER, item.kind, item.tmdb_id, item.rating, now));
    if (item.rating !== "not_seen") {
      // Watched it, so it comes off My list.
      statements.push(db.prepare("DELETE FROM watchlist WHERE viewer = ? AND kind = ? AND tmdb_id = ?")
        .bind(VIEWER, item.kind, item.tmdb_id));
    }
  }
  if (statements.length) await db.batch(statements);
  return json({ saved: items.length, before });
}

async function takeBackRating(request, db) {
  let item;
  try { item = await readBody(request, validateRatingUndo); } catch (error) { return json({ error: error.message }, 400); }
  await undoRating(db, item);
  return json({ undone: true });
}

// Read the request and check it. Throws if it isn't valid JSON or fails the check.
async function readBody(request, check) {
  return check(await request.json());
}

async function dismiss(request, db) {
  let item;
  try { item = await readBody(request, validateDismissal); } catch (error) { return json({ error: error.message }, 400); }
  return json({ dismissed: true, new_genres: await dismissTitle(db, item) });
}

async function undoDismiss(request, db) {
  let item;
  try { item = await readBody(request, validateUndo); } catch (error) { return json({ error: error.message }, 400); }
  await undoDismissal(db, item);
  return json({ undone: true });
}

// Turn a genre down without needing a title to dismiss.
async function addGenre(request, db) {
  const { genre } = await request.json().catch(() => ({}));
  const known = typeof genre === "string"
    && await db.prepare("SELECT 1 FROM taste_words WHERE feature = ?").bind(`genre:${genre}`).first();
  if (!known) return json({ error: "Which genre?" }, 400);
  await db.prepare("INSERT OR IGNORE INTO genre_dislikes (viewer, genre, created_at) VALUES (?, ?, ?)")
    .bind(VIEWER, genre, new Date().toISOString()).run();
  return json({ added: true });
}

async function getStarters(url, db) {
  try {
    return json(await starters(db, url.searchParams.get("theme")));
  } catch (error) { return json({ error: error.message }, 400); }
}

async function undoGenre(request, db) {
  const body = await request.json().catch(() => ({}));
  if (typeof body.genre !== "string" || !body.genre) return json({ error: "Which genre?" }, 400);
  await db.prepare("DELETE FROM genre_dislikes WHERE viewer = ? AND genre = ?").bind(VIEWER, body.genre).run();
  return json({ removed: true });
}

async function getReasons(url, db) {
  let title;
  try {
    title = validateKey({ kind: url.searchParams.get("kind"), tmdb_id: Number(url.searchParams.get("tmdb_id")) });
  } catch (error) { return json({ error: error.message }, 400); }
  return json(await reasonsFor(db, title.kind, title.tmdb_id));
}

async function setReasons(request, db) {
  try {
    await saveReasons(db, await readBody(request, validateReasons));
  } catch (error) { return json({ error: error.message }, 400); }
  return json({ saved: true });
}

// Take one reason back from every title that has it.
async function removeReason(request, db) {
  const body = await request.json().catch(() => ({}));
  if (typeof body.feature !== "string" || !body.feature) return json({ error: "Which reason?" }, 400);
  await db.prepare("DELETE FROM rating_reasons WHERE viewer = ? AND feature = ?").bind(VIEWER, body.feature).run();
  return json({ removed: true });
}

async function addToWatchlist(request, db) {
  let item;
  try { item = await readBody(request, validateTitle); } catch (error) { return json({ error: error.message }, 400); }
  await db.batch([
    saveTitle(db, item),
    db.prepare("INSERT OR IGNORE INTO watchlist (viewer, kind, tmdb_id, added_at) VALUES (?, ?, ?, ?)")
      .bind(VIEWER, item.kind, item.tmdb_id, new Date().toISOString()),
  ]);
  return json({ saved: true });
}

async function removeFromWatchlist(request, db) {
  let item;
  try { item = await readBody(request, validateTitle); } catch (error) { return json({ error: error.message }, 400); }
  await db.prepare("DELETE FROM watchlist WHERE viewer = ? AND kind = ? AND tmdb_id = ?")
    .bind(VIEWER, item.kind, item.tmdb_id).run();
  return json({ removed: true });
}

// My list, newest first, with where each title streams and whether it may leave.
// Same query as watchlist_items() in next_up/db.py.
async function signIn(request, env) {
  const form = await request.formData();
  if (!safeEqual(form.get("password") || "", env.APP_PASSWORD)) {
    return loginPage("That password didn't work. Try again.");
  }
  const cookie = `next_up_session=${await sessionToken(env.APP_PASSWORD)}; Path=/; Max-Age=${ONE_YEAR}; HttpOnly; Secure; SameSite=Lax`;
  return new Response(null, { status: 303, headers: { Location: "/", "Set-Cookie": cookie } });
}

function loginPage(error = "") {
  const message = error ? `<p class="error">${error}</p>` : "";
  return html(`<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Next Up: sign in</title>
<script>
  // Same light or dark choice as the app (see applyLook in index.html).
  let look = "auto";
  try { look = localStorage.getItem("look") || "auto"; } catch {}
  const dark = look === "dark" || (look !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.look = dark ? "dark" : "light";
</script>
<style>
  :root { --bg: #eeecea; --card: #fff; --text: #1c1917; --muted: #635d58; --line: #dedad7; --accent: #1d5bdb; --on-accent: #fff; --error: #b91c1c; color-scheme: light; }
  :root[data-look="dark"] { --bg: #131110; --card: #211e1c; --text: #f5f5f4; --muted: #b0a9a4; --line: #3d3835; --accent: #7ab0fb; --on-accent: #10213d; --error: #fca5a5; color-scheme: dark; }
  body { margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }
  form { max-width: 360px; margin: 15vh auto 0; padding: 24px; background: var(--card); border: 1px solid var(--line); border-radius: 12px; }
  h1 { font-size: 22px; margin: 0 0 4px; } p { color: var(--muted); margin: 0 0 16px; }
  input { width: 100%; box-sizing: border-box; padding: 12px; font-size: 16px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--text); }
  button { width: 100%; margin-top: 12px; padding: 12px; font-size: 16px; border: 0; border-radius: 8px; background: var(--accent); color: var(--on-accent); }
  .error { color: var(--error); }
</style></head>
<body><form method="post" action="/login">
  <h1>Next Up</h1><p>What to watch next.</p>${message}
  <input type="password" name="password" placeholder="Password" autocomplete="current-password" autofocus required>
  <button type="submit">Sign in</button>
</form></body></html>`);
}

function html(body) {
  return new Response(body, { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } });
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

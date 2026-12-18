// The Next Up website, running as a Cloudflare Worker.
//
// It shows the same page as the Codespace app (next_up/static/index.html)
// and answers the same four questions, reading from the D1 database that
// the nightly job fills:
//   GET  /api/picks    tonight's picks, minus anything you've rated since
//   GET  /api/filters  the quick filter chips
//   GET  /api/grid     the next tap-grid titles, minus anything answered
//   GET  /api/profile  your rating counts and the titles steering picks
//   POST /api/ratings  save ratings right away
//   POST /api/dismiss  "not interested" or "not tonight" on a pick
//   GET/POST /api/watchlist, POST /api/watchlist/remove  My list
// Everything sits behind a password (the APP_PASSWORD secret).

import PAGE from "../../next_up/static/index.html";
import TOUCH_ICON from "../../next_up/static/apple-touch-icon.png";
import ICON_192 from "../../next_up/static/icon-192.png";
import ICON_512 from "../../next_up/static/icon-512.png";
import MANIFEST from "../../next_up/static/manifest.webmanifest";
import {
  isAuthorized, pickQuery, safeEqual, sessionToken, validateDismissal, validateRatings, validateTitle, withLinks,
} from "./logic.js";

// The detail columns the page shows, from the nightly job's TMDB lookups.
const DETAILS = "td.overview, td.genres, td.trailer_key, td.imdb_id, td.length";

// Files anyone can load, even before signing in: the icon and app details,
// so a phone can show the icon when it's added to the home screen.
const PUBLIC_FILES = {
  "/apple-touch-icon.png": [TOUCH_ICON, "image/png"],
  "/icon-192.png": [ICON_192, "image/png"],
  "/icon-512.png": [ICON_512, "image/png"],
  "/manifest.webmanifest": [MANIFEST, "application/manifest+json"],
};

const VIEWER = "me";
const PICKS_SHOWN = 10;
const GRID_SHOWN = 24;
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
      if (url.pathname === "/api/filters") return json(await filters(env.DB));
      if (url.pathname === "/api/grid") return json(await grid(env.DB));
      if (url.pathname === "/api/profile") return json(await profile(env.DB));
      if (url.pathname === "/api/ratings" && request.method === "POST") return saveRatings(request, env.DB);
      if (url.pathname === "/api/dismiss" && request.method === "POST") return dismiss(request, env.DB);
      if (url.pathname === "/api/watchlist" && request.method === "GET") return json(await watchlist(env.DB));
      if (url.pathname === "/api/watchlist" && request.method === "POST") return addToWatchlist(request, env.DB);
      if (url.pathname === "/api/watchlist/remove" && request.method === "POST") return removeFromWatchlist(request, env.DB);
      if (url.pathname === "/api/genres/remove" && request.method === "POST") return undoGenre(request, env.DB);
    } catch (error) {
      return json({ error: `Something went wrong: ${error.message}` }, 500);
    }
    return json({ error: "Not found" }, 404);
  },
};

async function filters(db) {
  const { results } = await db.prepare("SELECT key, label FROM quick_filters ORDER BY position").all();
  return { filters: results };
}

async function picks(db, kind, filter) {
  const query = pickQuery(kind, filter);
  const { results } = await db.prepare(
    `SELECT p.kind, p.tmdb_id, p.title, p.year, p.poster_url, p.services, p.reason, p.scores, ${DETAILS}
     FROM picks p
     LEFT JOIN title_details td ON td.kind = p.kind AND td.tmdb_id = p.tmdb_id
     WHERE p.list = ?4 AND (?5 IS NULL OR p.kind = ?5)
       AND NOT EXISTS (SELECT 1 FROM ratings r WHERE r.viewer = ?1 AND r.kind = p.kind
                       AND r.tmdb_id = p.tmdb_id AND r.rating != 'not_seen')
       AND NOT EXISTS (SELECT 1 FROM dismissals d WHERE d.viewer = ?1 AND d.kind = p.kind
                       AND d.tmdb_id = p.tmdb_id AND (d.hidden_until IS NULL OR d.hidden_until > ?2))
       AND NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.viewer = ?1 AND w.kind = p.kind AND w.tmdb_id = p.tmdb_id)
     ORDER BY p.position LIMIT ?3`,
  ).bind(VIEWER, new Date().toISOString(), PICKS_SHOWN, query.list, query.kind).all();
  if (!results.length) {
    const any = await db.prepare("SELECT COUNT(*) AS n FROM picks").first();
    if (!any.n) {
      return { picks: [], needs_sync: true,
        message: "No picks yet. They're prepared overnight. To make them now, run the Nightly workflow on GitHub." };
    }
  }
  return { picks: results.map(withLinks) };
}

async function grid(db) {
  const { results } = await db.prepare(
    `SELECT g.kind, g.tmdb_id, g.title, g.year, g.poster_url
     FROM grid_queue g
     WHERE NOT EXISTS (SELECT 1 FROM ratings r WHERE r.viewer = ? AND r.kind = g.kind AND r.tmdb_id = g.tmdb_id)
     ORDER BY g.position LIMIT ?`,
  ).bind(VIEWER, GRID_SHOWN).all();
  if (!results.length) {
    return { titles: [], message: "That's everything for today. New titles arrive with the nightly update." };
  }
  return { titles: results };
}

async function profile(db) {
  const counts = { loved: 0, liked: 0, meh: 0, bailed: 0, not_seen: 0 };
  const { results: rows } = await db.prepare(
    "SELECT rating, COUNT(*) AS n FROM ratings WHERE viewer = ? GROUP BY rating",
  ).bind(VIEWER).all();
  for (const row of rows) counts[row.rating] = row.n;
  const { results: taste } = await db.prepare(
    `SELECT t.kind, t.tmdb_id, t.title, t.year, t.poster_url, r.rating
     FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
     WHERE r.viewer = ? AND r.rating IN ('loved', 'liked')
     ORDER BY r.rating = 'loved' DESC, r.rated_at DESC`,
  ).bind(VIEWER).all();
  const { results: genres } = await db.prepare(
    "SELECT genre FROM genre_dislikes WHERE viewer = ? ORDER BY genre",
  ).bind(VIEWER).all();
  return { counts, taste, disliked_genres: genres.map((row) => row.genre) };
}

async function saveRatings(request, db) {
  let items;
  try {
    items = validateRatings(await request.json());
  } catch (error) {
    return json({ error: error.message }, 400);
  }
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
  return json({ saved: items.length });
}

function saveTitle(db, item) {
  return db.prepare(
    `INSERT INTO titles (kind, tmdb_id, title, year, poster_url) VALUES (?, ?, ?, ?, ?)
     ON CONFLICT (kind, tmdb_id) DO UPDATE SET title = excluded.title,
       year = COALESCE(excluded.year, titles.year), poster_url = COALESCE(excluded.poster_url, titles.poster_url)`,
  ).bind(item.kind, item.tmdb_id, item.title, item.year, item.poster_url);
}

// Read the request and check it. Throws if it isn't valid JSON or fails the check.
async function readBody(request, check) {
  return check(await request.json());
}

async function dismiss(request, db) {
  let item;
  try { item = await readBody(request, validateDismissal); } catch (error) { return json({ error: error.message }, 400); }
  const now = new Date().toISOString();
  await db.batch([
    saveTitle(db, item),
    db.prepare(
      "INSERT OR REPLACE INTO dismissals (viewer, kind, tmdb_id, reason, hidden_until, created_at) VALUES (?, ?, ?, ?, ?, ?)",
    ).bind(VIEWER, item.kind, item.tmdb_id, item.reason, item.hidden_until, now),
    ...item.genres.map((genre) => db.prepare(
      "INSERT OR IGNORE INTO genre_dislikes (viewer, genre, created_at) VALUES (?, ?, ?)",
    ).bind(VIEWER, genre, now)),
  ]);
  return json({ dismissed: true });
}

async function undoGenre(request, db) {
  const body = await request.json().catch(() => ({}));
  if (typeof body.genre !== "string" || !body.genre) return json({ error: "Which genre?" }, 400);
  await db.prepare("DELETE FROM genre_dislikes WHERE viewer = ? AND genre = ?").bind(VIEWER, body.genre).run();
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
async function watchlist(db) {
  const { results } = await db.prepare(
    `SELECT w.kind, w.tmdb_id, t.title, t.year, t.poster_url, ${DETAILS},
            (SELECT GROUP_CONCAT(a.service, ', ') FROM availability a
             WHERE a.kind = w.kind AND a.tmdb_id = w.tmdb_id) AS services,
            (SELECT MIN(d.leaving_date) FROM departures d WHERE LOWER(d.title) = LOWER(t.title)) AS leaving_date
     FROM watchlist w JOIN titles t ON t.kind = w.kind AND t.tmdb_id = w.tmdb_id
     LEFT JOIN title_details td ON td.kind = w.kind AND td.tmdb_id = w.tmdb_id
     WHERE w.viewer = ? ORDER BY w.added_at DESC`,
  ).bind(VIEWER).all();
  return { items: results.map(withLinks) };
}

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
<style>
  :root { --bg: #fafaf9; --card: #fff; --text: #1c1917; --muted: #78716c; --line: #e7e5e4; --accent: #2563eb; }
  @media (prefers-color-scheme: dark) { :root { --bg: #1c1917; --card: #292524; --text: #f5f5f4; --muted: #a8a29e; --line: #44403c; --accent: #60a5fa; } }
  body { margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }
  form { max-width: 360px; margin: 15vh auto 0; padding: 24px; background: var(--card); border: 1px solid var(--line); border-radius: 12px; }
  h1 { font-size: 22px; margin: 0 0 4px; } p { color: var(--muted); margin: 0 0 16px; }
  input { width: 100%; box-sizing: border-box; padding: 12px; font-size: 16px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--text); }
  button { width: 100%; margin-top: 12px; padding: 12px; font-size: 16px; border: 0; border-radius: 8px; background: var(--accent); color: #fff; }
  .error { color: #dc2626; }
</style></head>
<body><form method="post" action="/login">
  <h1>Next Up</h1><p>What to watch tonight.</p>${message}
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

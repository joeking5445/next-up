// Reading and writing the D1 database, shared by the website (index.js)
// and the Claude connector (mcp.js).

import { pickQuery, withLinks } from "./logic.js";

export const VIEWER = "me";
export const PICKS_SHOWN = 10;
const GRID_SHOWN = 24;
// The hand-picked chip (next_up/one_of_a_kind.py). It shows every title, not
// just the top 10, and keeps the ones on My list.
const ONE_OF_A_KIND = "filter:one_of_a_kind";
const MOST_ONE_OF_A_KIND = 200;

// The detail columns the page shows, from the nightly job's TMDB lookups.
const DETAILS = "td.overview, td.genres, td.trailer_key, td.imdb_id, td.length";

// The columns scoreText() and awardLine() need, from the catalog table as "c".
export const SCORES = "c.rt_score, c.rt_audience_score, c.rt_checked_at, c.imdb_score, c.metacritic_score, c.awards";

export async function filters(db) {
  const { results } = await db.prepare("SELECT key, label FROM quick_filters ORDER BY position").all();
  return { filters: results };
}

export async function picks(db, kind, filter, limit = null) {
  const query = pickQuery(kind, filter);
  const handPicked = query.list === ONE_OF_A_KIND;
  const most = limit ?? (handPicked ? MOST_ONE_OF_A_KIND : PICKS_SHOWN);
  const { results } = await db.prepare(
    `SELECT p.kind, p.tmdb_id, p.title, p.year, p.poster_url, p.services, p.reason, ${SCORES}, ${DETAILS},
            o.style, o.style_position, o.why,
            EXISTS (SELECT 1 FROM watchlist w WHERE w.viewer = ?1 AND w.kind = p.kind AND w.tmdb_id = p.tmdb_id) AS saved
     FROM picks p
     LEFT JOIN one_of_a_kind o ON o.kind = p.kind AND o.tmdb_id = p.tmdb_id
     LEFT JOIN catalog c ON c.kind = p.kind AND c.tmdb_id = p.tmdb_id
     LEFT JOIN title_details td ON td.kind = p.kind AND td.tmdb_id = p.tmdb_id
     WHERE p.list = ?4 AND (?5 IS NULL OR p.kind = ?5)
       AND NOT EXISTS (SELECT 1 FROM ratings r WHERE r.viewer = ?1 AND r.kind = p.kind
                       AND r.tmdb_id = p.tmdb_id AND r.rating != 'not_seen')
       AND NOT EXISTS (SELECT 1 FROM dismissals d WHERE d.viewer = ?1 AND d.kind = p.kind
                       AND d.tmdb_id = p.tmdb_id AND (d.hidden_until IS NULL OR d.hidden_until > ?2))
       AND (?6 OR NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.viewer = ?1 AND w.kind = p.kind AND w.tmdb_id = p.tmdb_id))
     ORDER BY p.position LIMIT ?3`,
  ).bind(VIEWER, new Date().toISOString(), most, query.list, query.kind, handPicked ? 1 : 0).all();
  if (!results.length) {
    const any = await db.prepare("SELECT COUNT(*) AS n FROM picks").first();
    if (!any.n) {
      return { picks: [], needs_sync: true,
        message: "No picks yet. They're prepared overnight. To make them now, run the Nightly workflow on GitHub." };
    }
  }
  // Scores are read from the catalog, not the text saved with the pick, so a
  // change to how they're worded shows up without waiting for a nightly run.
  return { picks: results.map((row) => withLinks({ ...row, scores: scoreText(row), rt_scores: rtScores(row), award: awardLine(row) })) };
}

export async function grid(db) {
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

export async function profile(db) {
  const counts = { loved: 0, liked: 0, meh: 0, bailed: 0, not_seen: 0 };
  const { results: rows } = await db.prepare(
    "SELECT rating, COUNT(*) AS n FROM ratings WHERE viewer = ? GROUP BY rating",
  ).bind(VIEWER).all();
  for (const row of rows) counts[row.rating] = row.n;
  const { results: taste } = await db.prepare(
    `SELECT t.kind, t.tmdb_id, t.title, t.year, t.poster_url, r.rating,
            EXISTS (SELECT 1 FROM rating_reasons rr WHERE rr.viewer = r.viewer AND rr.kind = r.kind
                    AND rr.tmdb_id = r.tmdb_id) AS has_reasons
     FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
     WHERE r.viewer = ? AND r.rating IN ('loved', 'liked')
     ORDER BY r.rating = 'loved' DESC, r.rated_at DESC`,
  ).bind(VIEWER).all();
  const { results: genres } = await db.prepare(
    "SELECT genre FROM genre_dislikes WHERE viewer = ? ORDER BY genre",
  ).bind(VIEWER).all();
  // Only reasons on titles still loved or liked, because only those count.
  const { results: reasons } = await db.prepare(
    `SELECT rr.feature, COUNT(*) AS titles FROM rating_reasons rr
     JOIN ratings r ON r.viewer = rr.viewer AND r.kind = rr.kind AND r.tmdb_id = rr.tmdb_id
     WHERE rr.viewer = ? AND r.rating IN ('loved', 'liked')
     GROUP BY rr.feature ORDER BY titles DESC, rr.feature`,
  ).bind(VIEWER).all();
  return { counts, taste, disliked_genres: genres.map((row) => row.genre),
    reasons: reasons.map((row) => ({ ...row, label: labelOf(row.feature) })) };
}

export function saveTitle(db, item) {
  return db.prepare(
    `INSERT INTO titles (kind, tmdb_id, title, year, poster_url) VALUES (?, ?, ?, ?, ?)
     ON CONFLICT (kind, tmdb_id) DO UPDATE SET title = excluded.title,
       year = COALESCE(excluded.year, titles.year), poster_url = COALESCE(excluded.poster_url, titles.poster_url)`,
  ).bind(item.kind, item.tmdb_id, item.title, item.year, item.poster_url);
}

export async function watchlist(db) {
  const { results } = await db.prepare(
    `SELECT w.kind, w.tmdb_id, t.title, t.year, t.poster_url, ${DETAILS}, ${SCORES}, c.kind IS NOT NULL AS in_catalog,
            (SELECT GROUP_CONCAT(a.service, ', ') FROM availability a
             WHERE a.kind = w.kind AND a.tmdb_id = w.tmdb_id) AS services,
            (SELECT MIN(d.leaving_date) FROM departures d WHERE LOWER(d.title) = LOWER(t.title)) AS leaving_date
     FROM watchlist w JOIN titles t ON t.kind = w.kind AND t.tmdb_id = w.tmdb_id
     LEFT JOIN title_details td ON td.kind = w.kind AND td.tmdb_id = w.tmdb_id
     LEFT JOIN catalog c ON c.kind = w.kind AND c.tmdb_id = w.tmdb_id
     WHERE w.viewer = ? ORDER BY w.added_at DESC`,
  ).bind(VIEWER).all();
  // A title that was never in the catalog has never had its scores looked up.
  return { items: results.map((row) => withLinks({ ...row, scores: row.in_catalog ? scoreText(row) : null, rt_scores: rtScores(row), award: awardLine(row) })) };
}

// One Rotten Tomatoes score, or a plain note that there isn't one.
function rtText(name, value, checked) {
  if (value != null) return `${name} ${value}%`;
  return checked ? `${name}: no score` : `${name}: not checked yet`;
}

// Both Rotten Tomatoes scores, always. This is the line on the card.
// Same as rt_scores() in next_up/picks.py.
export function rtScores(row) {
  return [
    rtText("RT critics", row.rt_score, row.rt_checked_at),
    rtText("RT audience", row.rt_audience_score, row.rt_checked_at),
  ].join(", ");
}

// The big award a title won, such as "Won 4 Oscars", or null. This is on the
// card. Nominations and smaller awards are left for the details sheet.
// Same as award_line() in next_up/picks.py.
export function awardLine(row) {
  return /^Won \d+ [^.\d]*[^.\d\s]/.exec(row.awards || "")?.[0] ?? null;
}

// Every score as one line, Rotten Tomatoes first, such as
// "RT critics 99%, RT audience 95%, IMDb 8.0". This is in the details sheet.
// Same as score_label() in next_up/picks.py.
export function scoreText(row) {
  const parts = [rtScores(row)];
  if (row.imdb_score != null) parts.push(`IMDb ${(row.imdb_score / 10).toFixed(1)}`);
  if (row.metacritic_score != null) parts.push(`Metacritic ${row.metacritic_score}`);
  return parts.join(", ");
}

// Full cards for titles Ask Next Up chose, in the order given: where each
// streams, details, scores and a poster if Next Up has one.
export async function titleCards(db, keys) {
  const cards = [];
  for (const { kind, tmdb_id } of keys) {
    const row = await db.prepare(
      `SELECT c.kind, c.tmdb_id, c.title, c.year, ${SCORES}, ${DETAILS},
              COALESCE((SELECT t.poster_url FROM titles t WHERE t.kind = c.kind AND t.tmdb_id = c.tmdb_id),
                       (SELECT p.poster_url FROM picks p WHERE p.kind = c.kind AND p.tmdb_id = c.tmdb_id LIMIT 1),
                       (SELECT g.poster_url FROM grid_queue g WHERE g.kind = c.kind AND g.tmdb_id = c.tmdb_id LIMIT 1)) AS poster_url,
              (SELECT GROUP_CONCAT(a.service, ', ') FROM availability a WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id) AS services
       FROM catalog c LEFT JOIN title_details td ON td.kind = c.kind AND td.tmdb_id = c.tmdb_id
       WHERE c.kind = ? AND c.tmdb_id = ?`,
    ).bind(kind, tmdb_id).first();
    if (row) cards.push(withLinks({ ...row, scores: scoreText(row), rt_scores: rtScores(row), award: awardLine(row) }));
  }
  return cards;
}

// "Surprise me": titles ranked 50 to 150 for taste, so related to what the
// user likes but not their usual picks, and loved by critics. Shuffled, so
// asking twice gives different surprises.
export const SURPRISE_RANKS = [50, 150];
export async function surprises(db, kind, limit) {
  const { results } = await db.prepare(
    `SELECT p.kind, p.tmdb_id, p.title, p.year, p.poster_url, p.services, p.reason, p.position + 1 AS taste_rank,
            ${SCORES}, ${DETAILS}
     FROM picks p
     JOIN catalog c ON c.kind = p.kind AND c.tmdb_id = p.tmdb_id
     LEFT JOIN title_details td ON td.kind = p.kind AND td.tmdb_id = p.tmdb_id
     WHERE p.list = 'all' AND p.position BETWEEN ?2 AND ?3 AND (?4 IS NULL OR p.kind = ?4)
       AND (c.rt_score >= 90 OR (c.rt_score IS NULL AND c.imdb_score >= 80))
       AND NOT EXISTS (SELECT 1 FROM ratings r WHERE r.viewer = ?1 AND r.kind = p.kind
                       AND r.tmdb_id = p.tmdb_id AND r.rating != 'not_seen')
       AND NOT EXISTS (SELECT 1 FROM dismissals d WHERE d.viewer = ?1 AND d.kind = p.kind AND d.tmdb_id = p.tmdb_id)
       AND NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.viewer = ?1 AND w.kind = p.kind AND w.tmdb_id = p.tmdb_id)
     ORDER BY RANDOM() LIMIT ?5`,
  ).bind(VIEWER, SURPRISE_RANKS[0] - 1, SURPRISE_RANKS[1] - 1, kind, limit).all();
  return results.map((row) => withLinks({ ...row, scores: scoreText(row), rt_scores: rtScores(row), award: awardLine(row) }));
}

// Hide a title, and turn down its genres if any were picked. Returns only the
// genres that weren't turned down already, so Undo knows which to take back.
export async function dismissTitle(db, item) {
  const { results } = await db.prepare("SELECT genre FROM genre_dislikes WHERE viewer = ?").bind(VIEWER).all();
  const already = new Set(results.map((row) => row.genre));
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
  return item.genres.filter((genre) => !already.has(genre));
}

// How a title stood before a new rating, so Back can restore it.
export async function beforeRating(db, item) {
  const key = [VIEWER, item.kind, item.tmdb_id];
  const rated = await db.prepare("SELECT rating FROM ratings WHERE viewer = ? AND kind = ? AND tmdb_id = ?").bind(...key).first();
  const listed = await db.prepare("SELECT added_at FROM watchlist WHERE viewer = ? AND kind = ? AND tmdb_id = ?").bind(...key).first();
  return { rating: rated?.rating ?? null, list_added_at: listed?.added_at ?? null };
}

// Put the title back as it was, including its place on My list.
export async function undoRating(db, item) {
  const key = [VIEWER, item.kind, item.tmdb_id];
  const { rating, list_added_at: addedAt } = item.before;
  const statements = [rating
    ? db.prepare("UPDATE ratings SET rating = ? WHERE viewer = ? AND kind = ? AND tmdb_id = ?").bind(rating, ...key)
    : db.prepare("DELETE FROM ratings WHERE viewer = ? AND kind = ? AND tmdb_id = ?").bind(...key)];
  if (addedAt) {
    statements.push(db.prepare("INSERT OR IGNORE INTO watchlist (viewer, kind, tmdb_id, added_at) VALUES (?, ?, ?, ?)")
      .bind(...key, addedAt));
  }
  await db.batch(statements);
}

// Same as undo_dismissal() in next_up/db.py.
export async function undoDismissal(db, item) {
  await db.batch([
    db.prepare("DELETE FROM dismissals WHERE viewer = ? AND kind = ? AND tmdb_id = ?")
      .bind(VIEWER, item.kind, item.tmdb_id),
    ...item.genres.map((genre) => db.prepare("DELETE FROM genre_dislikes WHERE viewer = ? AND genre = ?")
      .bind(VIEWER, genre)),
  ]);
}

// Why I liked it -------------------------------------------------------------

const REASONS_OFFERED = 10;
// Keywords ending in one of these name a sub-genre, such as "space opera".
const SUB_GENRE = /(documentary|comedy|horror|thriller|fantasy|drama|opera|epic|noir|western|mystery|romance|romcom|sitcom|sorcery|procedural|heist|anime|musical|whodunit|satire|sci-fi|fiction|punk|slasher)$/;

// "kw:heist" becomes "heist". Same as label() in next_up/taste.py.
function labelOf(feature) {
  return feature.slice(feature.indexOf(":") + 1).toLowerCase();
}

function split(text) {
  return (text || "").split(",").map((part) => part.trim()).filter(Boolean);
}

// The known words among these features. D1 takes 100 values per query.
async function knownWords(db, features) {
  const some = features.slice(0, 100);
  if (!some.length) return [];
  const { results } = await db.prepare(
    `SELECT feature, label, titles FROM taste_words WHERE feature IN (${some.map(() => "?").join(", ")})`,
  ).bind(...some).all();
  return results;
}

// Reasons to offer for one title: its sub-genres first, then its other
// keywords, most specific first, then its broad genres. Plus what you chose before.
export async function reasonsFor(db, kind, tmdbId) {
  const row = await db.prepare("SELECT genres, keywords FROM title_details WHERE kind = ? AND tmdb_id = ?")
    .bind(kind, tmdbId).first();
  const own = [...split(row?.genres).map((g) => `genre:${g}`), ...split(row?.keywords).map((k) => `kw:${k.toLowerCase()}`)];
  const group = (w) => (w.feature.startsWith("genre:") ? 2 : SUB_GENRE.test(w.label) ? 0 : 1);
  const words = (await knownWords(db, own))
    .sort((a, b) => group(a) - group(b) || a.titles - b.titles || a.label.localeCompare(b.label));
  const { results: chosen } = await db.prepare(
    "SELECT feature FROM rating_reasons WHERE viewer = ? AND kind = ? AND tmdb_id = ? ORDER BY created_at, feature",
  ).bind(VIEWER, kind, tmdbId).all();
  const { results: any } = await db.prepare("SELECT 1 FROM taste_words LIMIT 1").all();
  const genres = words.filter((w) => group(w) === 2).slice(0, 3);
  const keywords = words.filter((w) => group(w) < 2).slice(0, REASONS_OFFERED - genres.length);
  return {
    ready: any.length > 0,
    suggestions: [...keywords, ...genres].map(({ feature, label }) => ({ feature, label })),
    chosen: chosen.map(({ feature }) => ({ feature, label: labelOf(feature) })),
  };
}

// Every word you can pick, for matching what's typed. The page asks once.
export async function tasteWords(db) {
  const { results } = await db.prepare("SELECT feature, label, titles FROM taste_words ORDER BY titles DESC, feature").all();
  return { words: results };
}

// Replace a title's reasons. A word Next Up doesn't know is refused, so a
// typo can never be saved, whatever the page sends. Words saved before are
// fine even if they've since dropped off the list.
export async function saveReasons(db, item) {
  const rated = await db.prepare(
    "SELECT 1 FROM ratings WHERE viewer = ? AND kind = ? AND tmdb_id = ? AND rating IN ('loved', 'liked')",
  ).bind(VIEWER, item.kind, item.tmdb_id).first();
  if (!rated) throw new Error("Rate it Loved or Liked first");
  const known = new Set((await knownWords(db, item.features)).map((w) => w.feature));
  (await reasonsFor(db, item.kind, item.tmdb_id)).chosen.forEach((c) => known.add(c.feature));
  const unknown = item.features.find((f) => !known.has(f));
  if (unknown) throw new Error(`Next Up doesn't know "${labelOf(unknown)}"`);
  const now = new Date().toISOString();
  await db.batch([
    db.prepare("DELETE FROM rating_reasons WHERE viewer = ? AND kind = ? AND tmdb_id = ?").bind(VIEWER, item.kind, item.tmdb_id),
    ...item.features.map((feature) => db.prepare(
      "INSERT INTO rating_reasons (viewer, kind, tmdb_id, feature, created_at) VALUES (?, ?, ?, ?, ?)",
    ).bind(VIEWER, item.kind, item.tmdb_id, feature, now)),
  ]);
}

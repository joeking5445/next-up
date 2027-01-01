// Small pieces of the website's logic, kept apart from the request handling
// so they can be tested with Node's built-in test runner (worker/test).

export const STORED_RATINGS = new Set(["loved", "liked", "meh", "bailed", "not_seen"]);
const KINDS = new Set(["tv", "movie"]);

// Check what the page sent before saving anything. Same rules as
// parse_ratings() in next_up/app.py.
export function validateRatings(body) {
  if (!body || !Array.isArray(body.ratings)) {
    throw new Error("Expected a list called 'ratings'");
  }
  return body.ratings.map((item) => {
    if (!STORED_RATINGS.has(item.rating)) {
      throw new Error(`Unknown rating: ${item.rating}`);
    }
    return { ...validateTitle(item), rating: item.rating };
  });
}

// Check a title and keep only its known fields; anything extra is dropped.
export function validateTitle(item) {
  if (!item || !KINDS.has(item.kind) || !Number.isInteger(item.tmdb_id) || !item.title) {
    throw new Error("Each title needs a kind, a tmdb_id and a title");
  }
  return {
    kind: item.kind,
    tmdb_id: item.tmdb_id,
    title: String(item.title),
    year: item.year == null ? null : String(item.year),
    poster_url: item.poster_url || null,
  };
}

// "Not interested" and "not my genre" hide a pick for good; "not tonight"
// for a week. Same rules as DISMISS_REASONS in next_up/db.py.
export const DISMISS_DAYS = { not_interested: null, not_tonight: 7, not_my_genre: null };

export function validateDismissal(body, now = new Date()) {
  if (!body || !(body.reason in DISMISS_DAYS)) {
    throw new Error(`Unknown reason: ${body && body.reason}`);
  }
  const genres = checkGenres(body.genres);
  if (body.reason === "not_my_genre" && !genres.length) throw new Error("Pick at least one genre");
  const days = DISMISS_DAYS[body.reason];
  const hiddenUntil = days ? new Date(now.getTime() + days * 86400000).toISOString() : null;
  return { ...validateTitle(body), reason: body.reason, hidden_until: hiddenUntil, genres };
}

// Undoing a dismissal: the title, and the genres that dismissal added.
export function validateUndo(body) {
  return { ...validateTitle(body), genres: checkGenres(body.genres) };
}

function checkGenres(genres) {
  genres = genres || [];
  if (!Array.isArray(genres) || genres.length > 10
      || !genres.every((g) => typeof g === "string" && g.length > 0 && g.length <= 40)) {
    throw new Error("Genres must be a short list of names");
  }
  return genres;
}

// Taking a rating back: the title, and how things stood before it, as
// saveRatings in index.js reported them. Null means "wasn't rated" or
// "wasn't on My list".
export function validateRatingUndo(body) {
  const before = body?.before || {};
  const rating = before.rating ?? null;
  const addedAt = before.list_added_at ?? null;
  if (rating !== null && !STORED_RATINGS.has(rating)) throw new Error(`Unknown rating: ${rating}`);
  if (addedAt !== null && (typeof addedAt !== "string" || Number.isNaN(Date.parse(addedAt)))) throw new Error("That isn't a date");
  return { ...validateTitle(body), before: { rating, list_added_at: addedAt } };
}

// What you liked about a title: a short list of features, such as
// "kw:heist" or "genre:Comedy". data.js then checks that each one is real.
export const MOST_REASONS = 10;
export function validateReasons(body) {
  const { kind, tmdb_id } = validateKey(body);
  const features = body.features;
  if (!Array.isArray(features) || features.length > MOST_REASONS
      || !features.every((f) => typeof f === "string" && /^(genre|kw):.{1,80}$/.test(f))) {
    throw new Error(`Reasons must be a list of ${MOST_REASONS} at most`);
  }
  return { kind, tmdb_id, features: [...new Set(features)] };
}

export function validateKey(item) {
  if (!item || !KINDS.has(item.kind) || !Number.isInteger(item.tmdb_id)) {
    throw new Error("Which title? It needs a kind and a tmdb_id");
  }
  return { kind: item.kind, tmdb_id: item.tmdb_id };
}

// Links for the details sheet, from what the nightly job saved.
export function withLinks(row) {
  return {
    ...row,
    trailer_url: row.trailer_key ? `https://www.youtube.com/watch?v=${row.trailer_key}` : null,
    imdb_url: row.imdb_id ? `https://www.imdb.com/title/${row.imdb_id}/` : null,
  };
}

// The value stored in the sign-in cookie. It's made from the password, so
// changing the password signs out every device.
export async function sessionToken(password) {
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(password), { name: "HMAC", hash: "SHA-256" }, false, ["sign"],
  );
  const signature = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode("next-up-session"));
  return [...new Uint8Array(signature)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function parseCookies(header) {
  const cookies = {};
  for (const part of (header || "").split(";")) {
    const index = part.indexOf("=");
    if (index > 0) cookies[part.slice(0, index).trim()] = part.slice(index + 1).trim();
  }
  return cookies;
}

// Compare two strings in a way that takes the same time whether they match
// early or late, so the comparison can't be used to guess the password.
export function safeEqual(a, b) {
  const x = new TextEncoder().encode(String(a));
  const y = new TextEncoder().encode(String(b));
  let difference = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    difference |= (x[i] || 0) ^ (y[i] || 0);
  }
  return difference === 0;
}

// Signed in with the cookie (the browser), or sending the password in a
// header (the one-time ratings upload from the Codespace).
export async function isAuthorized(request, password) {
  const header = request.headers.get("X-Next-Up-Password");
  if (header) return safeEqual(header, password);
  const cookie = parseCookies(request.headers.get("Cookie")).next_up_session;
  return Boolean(cookie) && safeEqual(cookie, await sessionToken(password));
}

export function pickList(kind) {
  return kind === "tv" || kind === "movie" ? kind : "all";
}

// Which saved list to read, and which kind to keep. A quick filter has one
// list for both kinds, so Shows or Movies narrows it down.
export function pickQuery(kind, filter) {
  const cleanKind = kind === "tv" || kind === "movie" ? kind : null;
  if (filter && /^[a-z0-9_]{1,30}$/.test(filter)) return { list: `filter:${filter}`, kind: cleanKind };
  return { list: pickList(kind), kind: null };
}

// "1h 34m" or "45m" to minutes; null when unknown.
export function minutesOf(length) {
  const match = /^(?:(\d+)h)?\s*(?:(\d+)m)?$/.exec(String(length || "").trim());
  if (!match || (!match[1] && !match[2])) return null;
  return Number(match[1] || 0) * 60 + Number(match[2] || 0);
}

// The taste web: the few themes that say most about your taste, and which
// ones show up together in the titles you loved and liked.

import { VIEWER } from "./data.js";

// JOE'S CHANGE: how many circles the web shows. Try 6 for a simpler web, or
// 10 for a busier one. Above 10, the labels start to touch on a phone.
export const MOST_THEMES = 8;

// Up to this many circles are kept for things you said you like, so your own
// words always show, even next to a genre you've watched thirty times.
const KEPT_FOR_SAID = 4;
// Broad genres are in almost everything, so only a few get in.
const MOST_GENRES = 3;
// Themes with more titles than this on your services, such as adventure.
const BROAD = 100;
// Two themes sharing at least this much of their titles are really one theme
// ("hobbit" and "elves"), so only the stronger one is shown.
const SAME_THEME = 0.6;

// Same numbers as RATING_WEIGHTS in next_up/taste.py and REASON_BOOST in
// next_up/config.py, so the web and your picks agree on what counts.
const WEIGHTS = { loved: 2, liked: 1, meh: -1, bailed: -2 };
const REASON_BOOST = 2;

const split = (text) => (text || "").split(",").map((part) => part.trim()).filter(Boolean);
const isLiked = (title) => title.rating === "loved" || title.rating === "liked";

// rated: rated titles, each with genres and keywords as text and reasons as a
// list. words: the known words, with how many titles on your services have
// each. size: how many titles are on your services.
export function buildWeb(rated, words, size, most = MOST_THEMES) {
  const known = new Map(words.map((word) => [word.feature, word]));
  const themes = new Map();
  rated.forEach((title, index) => {
    const weight = WEIGHTS[title.rating];
    if (!weight) return;
    const reasons = isLiked(title) ? title.reasons : [];
    const own = new Set([
      ...split(title.genres).map((genre) => `genre:${genre}`),
      ...split(title.keywords).map((keyword) => `kw:${keyword.toLowerCase()}`),
      ...reasons,
    ]);
    for (const feature of own) {
      if (!known.has(feature) && !reasons.includes(feature)) continue;
      if (!themes.has(feature)) themes.set(feature, { feature, points: 0, said: false, titles: [] });
      const theme = themes.get(feature);
      const said = reasons.includes(feature);
      theme.points += weight * (said ? 1 + REASON_BOOST : 1);
      theme.said = theme.said || said;
      if (isLiked(title)) theme.titles.push(index);
    }
  });

  // Rare themes say more about you than common ones, as in the ranking.
  const strength = (theme) => theme.points * Math.log((size + 1) / ((known.get(theme.feature)?.titles || 0) + 1));
  const ranked = [...themes.values()]
    .filter((theme) => theme.points > 0 && (theme.said || theme.titles.length > 1))
    .sort((a, b) => strength(b) - strength(a) || a.feature.localeCompare(b.feature));

  const chosen = [];
  const isGenre = (theme) => theme.feature.startsWith("genre:");
  const isBroad = (theme) => (known.get(theme.feature)?.titles || 0) > BROAD;
  // How much of a theme the chosen specific themes already cover, 0 to 1.
  // Counting it against a theme stops wizards, dragons and castles from
  // filling the web and leaving no room for superheroes.
  const covered = (theme) => {
    const seen = new Set(chosen.filter((other) => !isBroad(other)).flatMap((other) => other.titles));
    return theme.titles.filter((index) => seen.has(index)).length / (theme.titles.length || 1);
  };
  const fits = (theme) => !chosen.includes(theme)
    && !chosen.some((other) => overlap(theme, other) >= SAME_THEME)
    && !(isGenre(theme) && chosen.filter(isGenre).length >= MOST_GENRES);

  chosen.push(...ranked.filter((theme) => theme.said).slice(0, Math.min(KEPT_FOR_SAID, most)));
  while (chosen.length < most) {
    const left = ranked.filter(fits).map((theme) => ({ theme, value: strength(theme) * (1 - covered(theme)) }));
    const best = left.reduce((top, next) => (next.value > (top?.value || 0) ? next : top), null);
    if (!best) break;
    chosen.push(best.theme);
  }
  chosen.sort((a, b) => ranked.indexOf(a) - ranked.indexOf(b));

  // Send only the titles the web uses, and point each theme at them.
  const used = [...new Set(chosen.flatMap((theme) => theme.titles))];
  return {
    themes: chosen.map((theme) => ({
      feature: theme.feature,
      label: theme.feature.slice(theme.feature.indexOf(":") + 1).toLowerCase(),
      said: theme.said,
      titles: theme.titles.map((index) => used.indexOf(index)),
    })),
    titles: used.map((index) => {
      const { kind, tmdb_id, title, year, rating } = rated[index];
      return { kind, tmdb_id, title, year, rating };
    }),
  };
}

// Shared titles as a part of all the titles either theme has, 0 to 1.
function overlap(a, b) {
  const shared = a.titles.filter((index) => b.titles.includes(index)).length;
  return shared / (a.titles.length + b.titles.length - shared || 1);
}

export async function tasteWeb(db) {
  const { results: rated } = await db.prepare(
    `SELECT r.kind, r.tmdb_id, r.rating, t.title, t.year, td.genres, td.keywords
     FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
     LEFT JOIN title_details td ON td.kind = r.kind AND td.tmdb_id = r.tmdb_id
     WHERE r.viewer = ? AND r.rating != 'not_seen'
     ORDER BY r.rating = 'loved' DESC, r.rated_at DESC, r.kind, r.tmdb_id`,
  ).bind(VIEWER).all();
  const { results: reasons } = await db.prepare(
    "SELECT kind, tmdb_id, feature FROM rating_reasons WHERE viewer = ?",
  ).bind(VIEWER).all();
  const { results: words } = await db.prepare("SELECT feature, titles FROM taste_words").all();
  const { n: size } = await db.prepare("SELECT COUNT(*) AS n FROM catalog").first();
  const byTitle = new Map();
  for (const { kind, tmdb_id, feature } of reasons) {
    const key = kind + tmdb_id;
    byTitle.set(key, [...(byTitle.get(key) || []), feature]);
  }
  return buildWeb(rated.map((title) => ({ ...title, reasons: byTitle.get(title.kind + title.tmdb_id) || [] })), words, size);
}

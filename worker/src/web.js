// The taste web: you in the middle, and the themes in your taste on rings
// around you. The closer a theme is, the more you like it. The farthest ring
// is what you could explore: plenty on your services that you've hardly
// touched and haven't turned down.

import { VIEWER, titleCards } from "./data.js";

// JOE'S CHANGE: the most circles on each ring, from closest to farthest. Try
// [4, 4, 4, 4] for a calmer web. Above about 30 in all, labels get crowded on
// a phone.
export const MOST_PER_RING = [7, 9, 8, 7];

// A theme's interest is its average rating, from -2 (bailed) to 2 (loved).
// It's pulled toward 0 when there are few titles, so one lucky title can't
// reach the closest ring. Same formula as the affinity in next_up/taste.py.
const STRONG = 1.2;
const INTERESTED = 0.75;
const SMOOTHING = 2;
const WEIGHTS = { loved: 2, liked: 1, meh: -1, bailed: -2 };
const REASON_BOOST = 2;
// "Hardly touched": you rated two or fewer, out of at least this many. Two you
// liked is a start, not a gap, so that goes by interest.
const FEW_RATED = 2;
// Tapping "Not interested" on one title says little about its genre. Doing it
// this often, and twice as often as you liked one, says you're not into it.
const FEW_PASSES = 2;
const PLENTY = 10;
const [CLOSEST, MIDDLE, LESS, UNEXPLORED] = [0, 1, 2, 3];

// What can be a circle, in families. TMDB has thousands of keywords and most
// say nothing about taste ("california", "husband wife relationship"), so
// only these show, plus anything you named yourself as a reason. Each family
// gets two circles on the first three rings and one on the last, or dragons
// and wizards would fill the web.
const FAMILIES = [
  ["genre:Documentary", "kw:sports documentary", "kw:music documentary", "kw:biography", "kw:true crime"],
  ["genre:Fantasy", "kw:dragon", "kw:wizard", "kw:magic", "kw:epic fantasy", "kw:sword and sorcery", "kw:fantasy world", "kw:fairy tale"],
  ["genre:Adventure", "kw:survival", "kw:road trip", "kw:treasure hunt", "kw:pirate"],
  ["genre:Action", "kw:martial arts", "kw:samurai", "kw:spy", "kw:james bond"],
  ["kw:superhero", "kw:vigilante", "kw:supervillain"],
  ["genre:War", "genre:History", "kw:world war ii", "kw:world war i", "kw:period drama", "kw:historical fiction"],
  ["genre:Science Fiction", "kw:space opera", "kw:space travel", "kw:time travel", "kw:dystopia", "kw:post-apocalyptic future",
    "kw:alien", "kw:robot", "kw:artificial intelligence (a.i.)"],
  ["genre:Crime", "kw:organized crime", "kw:gangster", "kw:cartel", "kw:heist", "kw:neo-noir", "kw:police procedural"],
  ["genre:Mystery", "kw:whodunit", "kw:murder mystery"],
  ["genre:Thriller", "kw:psychological thriller", "kw:political thriller", "kw:courtroom drama"],
  ["genre:Horror", "kw:supernatural horror", "kw:psychological horror", "kw:slasher", "kw:vampire", "kw:zombie", "kw:giant monster"],
  ["genre:Comedy", "kw:sitcom", "kw:workplace comedy", "kw:dark comedy", "kw:satire", "kw:parody"],
  ["genre:Romance", "kw:romcom"],
  ["genre:Music", "kw:musical"],
  ["genre:Animation", "kw:anime", "kw:adult animation"],
  ["genre:Family", "kw:christmas"],
  ["kw:coming of age", "kw:high school"],
  ["genre:Western"], ["genre:Talk"], ["kw:medical drama"], ["kw:food"],
];
const FAMILY = new Map(FAMILIES.flatMap((features, family) => features.map((feature) => [feature, family])));
const MOST_PER_FAMILY = 2;
// Two themes sharing at least this much of their titles are really one
// ("documentary" and "sports documentary"), so only the stronger one shows.
const SAME_THEME = 0.6;
// How much more likely something you named yourself is to get a place.
const SAID_BONUS = 1.5;

const split = (text) => (text || "").split(",").map((part) => part.trim()).filter(Boolean);
const isLiked = (title) => title.rating === "loved" || title.rating === "liked";
const labelOf = (feature) => feature.slice(feature.indexOf(":") + 1).toLowerCase();
const GENRES = new Map([...FAMILY.keys()].filter((f) => f.startsWith("genre:")).map((f) => [labelOf(f), f]));

// A title's themes. TMDB has both a genre and a keyword called "horror", and
// shows often have only the keyword, so both count as the genre.
function themesOf(title) {
  return new Set([
    ...split(title.genres).map((genre) => `genre:${genre}`),
    ...split(title.keywords).map((k) => GENRES.get(k.toLowerCase()) || `kw:${k.toLowerCase()}`),
  ]);
}

// rated: rated titles, each with genres and keywords as text and reasons as a
// list. words: the known words, with how many titles on your services have
// each. turnedDown: genres you marked "Not my genre". passed: titles you tapped
// "Not interested" on, with genres and keywords.
export function buildWeb(rated, words, turnedDown = [], passed = [], mostPerRing = MOST_PER_RING) {
  const available = new Map(words.map((word) => [word.feature, word.titles]));
  const themes = new Map([...FAMILY.keys()].map((feature) => [feature, emptyTheme(feature)]));
  rated.forEach((title, index) => {
    const weight = WEIGHTS[title.rating];
    if (!weight) return;
    // Reasons say what you liked, so they stop counting on a title you later
    // rate down.
    const reasons = isLiked(title) ? title.reasons.map((r) => GENRES.get(labelOf(r)) || r) : [];
    for (const feature of new Set([...themesOf(title), ...reasons])) {
      const said = reasons.includes(feature);
      if (!themes.has(feature) && said) themes.set(feature, emptyTheme(feature));
      const theme = themes.get(feature);
      if (!theme) continue;
      const times = said ? 1 + REASON_BOOST : 1;
      theme.points += weight * times;
      theme.count += times;
      theme.said = theme.said || said;
      theme.titles.push(index);
    }
  });

  for (const title of passed) for (const feature of themesOf(title)) if (themes.has(feature)) themes.get(feature).passes += 1;

  const no = new Set(turnedDown.map((genre) => `genre:${genre}`));
  for (const theme of themes.values()) {
    theme.available = available.get(theme.feature) || 0;
    theme.liked = theme.titles.filter((index) => isLiked(rated[index])).length;
    theme.turnedDown = no.has(theme.feature);
    theme.interest = theme.points / (theme.count + SMOOTHING);
    theme.ring = ringOf(theme);
  }

  const chosen = [];
  mostPerRing.forEach((most, ring) => {
    const order = [...themes.values()].filter((theme) => theme.ring === ring)
      .sort((a, b) => b.turnedDown - a.turnedDown || weightOf(b) - weightOf(a) || a.feature.localeCompare(b.feature));
    const familyOf = (theme) => FAMILY.get(theme.feature);
    const inFamily = (theme) => chosen.filter((other) => familyOf(theme) !== undefined && familyOf(other) === familyOf(theme)
      && (ring === UNEXPLORED) === (other.ring === UNEXPLORED)).length;
    const room = () => chosen.filter((other) => other.ring === ring).length < most;
    const take = (theme, mostInFamily, strict = false) => {
      if (chosen.includes(theme) || !room()) return;
      // What you named yourself, or turned down, isn't squeezed out by family.
      if (inFamily(theme) >= mostInFamily && (strict || (!theme.said && !theme.turnedDown))) return;
      // Don't suggest romcoms to someone who passes on romance.
      if (ring === UNEXPLORED && chosen.some((other) => other.ring === LESS && familyOf(other) === familyOf(theme))) return;
      if (ring !== UNEXPLORED && chosen.some((other) => sameTheme(theme, other))) return;
      chosen.push(theme);
    };
    // On the two far rings, families with no circle yet go first, so the web
    // covers as many common genres as it can.
    if (ring >= LESS) order.filter((theme) => familyOf(theme) !== undefined).forEach((theme) => take(theme, 1, true));
    if (ring !== UNEXPLORED) order.forEach((theme) => take(theme, MOST_PER_FAMILY));
    // No room left closest to you: it's still something you like.
    if (ring === CLOSEST) order.filter((theme) => !chosen.includes(theme)).forEach((theme) => { theme.ring = MIDDLE; });
  });

  // Send only the titles the web uses, and point each theme at them.
  const used = [...new Set(chosen.flatMap((theme) => theme.titles))];
  return {
    themes: chosen.map((theme) => ({
      feature: theme.feature, label: labelOf(theme.feature), ring: theme.ring, said: theme.said,
      turned_down: theme.turnedDown, passes: theme.passes, available: theme.available, titles: theme.titles.map((index) => used.indexOf(index)),
    })),
    titles: used.map((index) => {
      const { kind, tmdb_id, title, year, rating } = rated[index];
      return { kind, tmdb_id, title, year, rating };
    }),
    links: yourLinks(chosen),
  };
}

function emptyTheme(feature) {
  return { feature, points: 0, count: 0, said: false, passes: 0, titles: [] };
}

// Which ring a theme belongs on, or null for nowhere.
function ringOf(theme) {
  // You said so yourself, so it's never close, whatever your ratings say.
  if (theme.turnedDown) return LESS;
  if (!theme.said && theme.passes >= FEW_PASSES && theme.passes >= 2 * theme.liked) return LESS;
  const few = theme.titles.length < FEW_RATED || (theme.titles.length === FEW_RATED && theme.interest < INTERESTED);
  if (few && !theme.said) return theme.available >= PLENTY ? UNEXPLORED : null;
  if (theme.interest >= STRONG && theme.titles.length > FEW_RATED) return CLOSEST;
  return theme.interest >= INTERESTED || theme.said ? MIDDLE : LESS;
}

// Who gets a place when a ring is full. On the last ring: whole genres, then
// what your services have most of. On the one before it: what you passed on or
// rated down most. Closer in: what you've rated most, favoring rarer themes, so
// "war" isn't pushed out by "comedy".
function weightOf(theme) {
  if (theme.ring === UNEXPLORED) return theme.available + (theme.feature.startsWith("genre:") ? 1000 : 0);
  if (theme.ring === LESS) return theme.titles.length - theme.liked + theme.passes;
  return theme.titles.length / (theme.available + PLENTY) ** 0.7 * (theme.said ? SAID_BONUS : 1);
}

function sameTheme(a, b) {
  if (!a.titles.length || !b.titles.length) return false;
  const shared = a.titles.filter((index) => b.titles.includes(index)).length;
  return shared / (a.titles.length + b.titles.length - shared || 1) >= SAME_THEME;
}

// How tied two themes are, 0 to 1, from how many titles they share. Dividing
// by their sizes keeps big genres from being tied to everything.
function tie(shared, a, b) {
  return shared / (Math.sqrt(a * b) || 1);
}

// Pairs of themes found in the same titles of yours, strongest first.
function yourLinks(themes) {
  const links = [];
  themes.forEach((theme, a) => themes.forEach((other, b) => {
    if (b <= a || theme.ring === UNEXPLORED || other.ring === UNEXPLORED) return;
    const shared = theme.titles.filter((index) => other.titles.includes(index)).length;
    if (shared) links.push({ a, b, shared, strength: tie(shared, theme.titles.length, other.titles.length), yours: true });
  }));
  return links.sort((x, y) => y.strength - x.strength);
}

// You've hardly rated the last ring, so its links come from your services
// instead: each theme joins the closer one it's most often found with.
// rows: genres and keywords of titles that have any of those far themes.
export function farLinks(themes, rows) {
  const sets = rows.map(themesOf);
  return themes.flatMap((far, a) => {
    if (far.ring !== UNEXPLORED) return [];
    const own = sets.filter((set) => set.has(far.feature));
    const best = themes.map((near, b) => {
      const shared = near.ring === UNEXPLORED ? 0 : own.filter((set) => set.has(near.feature)).length;
      return { a, b, shared, strength: tie(shared, own.length, near.available), yours: false };
    }).filter((link) => link.shared > 1).sort((x, y) => y.strength - x.strength);
    return best.slice(0, 1);
  });
}

async function rowsOf(db, sql, ...values) {
  const query = db.prepare(sql);
  return (await (values.length ? query.bind(...values) : query).all()).results;
}

// True for titles with a theme, given its name between commas: ",heist,".
const HAS_THEME = "instr(lower(',' || replace(coalesce(td.genres, '') || ',' || coalesce(td.keywords, ''), ', ', ',') || ','), ?) > 0";

export async function tasteWeb(db) {
  const all = (sql, ...values) => rowsOf(db, sql, ...values);
  const rated = await all(
    `SELECT r.kind, r.tmdb_id, r.rating, t.title, t.year, td.genres, td.keywords
     FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
     LEFT JOIN title_details td ON td.kind = r.kind AND td.tmdb_id = r.tmdb_id
     WHERE r.viewer = ? AND r.rating != 'not_seen'
     ORDER BY CASE r.rating WHEN 'loved' THEN 0 WHEN 'liked' THEN 1 WHEN 'meh' THEN 2 ELSE 3 END,
       r.rated_at DESC, r.kind, r.tmdb_id`, VIEWER);
  const reasons = await all("SELECT kind, tmdb_id, feature FROM rating_reasons WHERE viewer = ?", VIEWER);
  const words = await all("SELECT feature, titles FROM taste_words");
  const turnedDown = await all("SELECT genre FROM genre_dislikes WHERE viewer = ?", VIEWER);
  const passed = await all(
    `SELECT td.genres, td.keywords FROM dismissals d JOIN title_details td ON td.kind = d.kind AND td.tmdb_id = d.tmdb_id
     WHERE d.viewer = ? AND d.reason != 'not_tonight'`, VIEWER);
  const byTitle = new Map();
  for (const { kind, tmdb_id, feature } of reasons) {
    const key = kind + tmdb_id;
    byTitle.set(key, [...(byTitle.get(key) || []), feature]);
  }
  const web = buildWeb(rated.map((title) => ({ ...title, reasons: byTitle.get(title.kind + title.tmdb_id) || [] })),
    words, turnedDown.map((row) => row.genre), passed);

  const far = web.themes.filter((theme) => theme.ring === UNEXPLORED);
  if (far.length) {
    // The database finds the few titles needed, so the website doesn't have
    // to read all of them.
    const rows = await all(
      `SELECT td.genres, td.keywords FROM catalog c JOIN title_details td ON td.kind = c.kind AND td.tmdb_id = c.tmdb_id
       WHERE ${far.map(() => HAS_THEME).join(" OR ")}`,
      ...far.map((theme) => `,${theme.label},`));
    web.links.push(...farLinks(web.themes, rows));
  }
  return web;
}

// Where to start with a theme you've hardly touched: the titles on your
// services that critics and audiences both rate highest. Leaves out what you've
// seen, saved or dismissed, and genres you turned down.
const STARTERS = 3;
export async function starters(db, feature) {
  if (!FAMILY.has(feature)) throw new Error("Which theme?");
  const rows = await rowsOf(db,
    `SELECT c.kind, c.tmdb_id, td.genres FROM catalog c JOIN title_details td ON td.kind = c.kind AND td.tmdb_id = c.tmdb_id
     WHERE ${HAS_THEME} AND c.rt_score IS NOT NULL AND c.rt_audience_score IS NOT NULL
       AND EXISTS (SELECT 1 FROM availability a WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id)
       AND NOT EXISTS (SELECT 1 FROM ratings r WHERE r.viewer = ? AND r.kind = c.kind AND r.tmdb_id = c.tmdb_id AND r.rating != 'not_seen')
       AND NOT EXISTS (SELECT 1 FROM dismissals d WHERE d.viewer = ? AND d.kind = c.kind AND d.tmdb_id = c.tmdb_id)
       AND NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.viewer = ? AND w.kind = c.kind AND w.tmdb_id = c.tmdb_id)
     ORDER BY c.rt_score + c.rt_audience_score DESC, c.imdb_score DESC, c.tmdb_id LIMIT 60`,
    `,${labelOf(feature)},`, VIEWER, VIEWER, VIEWER);
  const no = new Set((await rowsOf(db, "SELECT genre FROM genre_dislikes WHERE viewer = ?", VIEWER)).map((row) => row.genre));
  const best = rows.filter((row) => !split(row.genres).some((genre) => no.has(genre))).slice(0, STARTERS);
  return { titles: await titleCards(db, best) };
}

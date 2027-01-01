// The Next Up connector for the Claude app: a small MCP server.
//
// MCP (Model Context Protocol) is how Claude talks to outside tools. Claude
// sends a JSON message to this address, such as "which tools do you have?"
// or "run get_tonights_picks", and this file answers. Each tool reads (or, for
// two of them, changes) the same D1 database as the website.
//
// The address includes a long secret code (the MCP_TOKEN secret), so only
// someone with the exact address can use it. That's checked in index.js.

import { PICKS_SHOWN, SCORES, VIEWER, picks, profile, saveTitle, scoreText, surprises, watchlist } from "./data.js";
import { minutesOf } from "./logic.js";

const PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26"];
const RATINGS = ["loved", "liked", "meh", "bailed"];
const KINDS = ["tv", "movie"];

const INSTRUCTIONS = `Next Up knows what's streaming on the user's services (HBO Max, Apple TV, Netflix, Peacock, Prime Video in the US), with scores, descriptions and the user's taste.
For "what should I watch" questions, start with get_tonights_picks, which is already ranked for this user. For a specific mood, topic, service, era or length, also use search_catalog with its filters. For "surprise me", use get_surprises.
When you mention a title's scores, always give both Rotten Tomatoes scores, critics and audience. If one is missing, say so and never guess it.
Only recommend titles that a tool returned, and say which service each is on. Use save_to_my_list or rate_title only when the user asks.`;

const TITLE_KEY = {
  kind: { type: "string", enum: KINDS, description: "tv or movie" },
  tmdb_id: { type: "integer", description: "The title's TMDB id, from another tool's result" },
};

export const TOOLS = [
  {
    name: "get_tonights_picks",
    title: "For you",
    description: "The user's top picks from their streaming services, ranked by quality and taste, each with the reason it was picked. Optionally only shows or movies, or one quick filter (documentary, sports, music, feel_good, one_of_a_kind). Use one_of_a_kind when the user wants something unlike anything else: it returns hand-picked titles, each with its style and what makes it special.",
    inputSchema: {
      type: "object",
      properties: {
        kind: { type: "string", enum: KINDS, description: "Only shows (tv) or only movies" },
        filter: { type: "string", description: "A quick filter key, such as documentary, sports, music, feel_good or one_of_a_kind" },
        limit: { type: "integer", minimum: 1, maximum: 25, description: "How many picks, 10 if left out" },
      },
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "search_catalog",
    title: "Search what's streaming",
    description: "Search every title on the user's services by words in the title, genres, keywords or description, for moods and topics like 'music documentary' or 'heist'. Filters narrow it by service, release year or movie length; with a filter the words are optional, so 'best on Peacock' is just service: Peacock. Best scored first. Shows the user's rating if they've rated it.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "A few words, such as 'music documentary' or 'british comedy'. Optional when a filter is used" },
        kind: { type: "string", enum: KINDS, description: "Only shows (tv) or only movies" },
        service: { type: "string", description: "Only titles on this service, such as Peacock or HBO Max" },
        year_min: { type: "integer", description: "Released in this year or later" },
        year_max: { type: "integer", description: "Released in this year or earlier. For 'before 1990', use 1989" },
        max_minutes: { type: "integer", minimum: 1, description: "Only movies this many minutes or shorter" },
        limit: { type: "integer", minimum: 1, maximum: 25, description: "How many results, 10 if left out" },
      },
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "get_surprises",
    title: "Surprise me",
    description: "Titles just outside the user's usual taste: ranked 50 to 150 for taste, so related to what they like but not their usual picks, and loved by critics (RT critics 90% or higher, or IMDb 8.0 with no critic score). Use for 'surprise me' or 'something different'. Shuffled each time.",
    inputSchema: {
      type: "object",
      properties: {
        kind: { type: "string", enum: KINDS, description: "Only shows (tv) or only movies" },
        limit: { type: "integer", minimum: 1, maximum: 25, description: "How many, 10 if left out" },
      },
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "get_my_taste",
    title: "My taste",
    description: "What the user loved, liked, found meh or bailed on, what they said they liked about titles, and the genres they turned down. Use it to explain or tailor recommendations.",
    inputSchema: { type: "object", properties: {} },
    annotations: { readOnlyHint: true },
  },
  {
    name: "get_my_list",
    title: "My list",
    description: "Titles the user saved to watch later, with where each streams and any date it may leave.",
    inputSchema: { type: "object", properties: {} },
    annotations: { readOnlyHint: true },
  },
  {
    name: "save_to_my_list",
    title: "Save to My list",
    description: "Save a title to the user's My list. Only when the user asks.",
    inputSchema: { type: "object", properties: TITLE_KEY, required: ["kind", "tmdb_id"] },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true },
  },
  {
    name: "rate_title",
    title: "Rate a title",
    description: "Record the user's rating of a title they watched: loved, liked, meh or bailed. It also takes the title off My list. Only when the user asks.",
    inputSchema: {
      type: "object",
      properties: { ...TITLE_KEY, rating: { type: "string", enum: RATINGS } },
      required: ["kind", "tmdb_id", "rating"],
    },
    annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true },
  },
];

// Answer one MCP request. Returns a Response.
export async function handleMcp(request, db) {
  if (request.method !== "POST") {
    return new Response("This address takes MCP POST requests.", { status: 405, headers: { Allow: "POST" } });
  }
  let message;
  try {
    message = await request.json();
  } catch {
    return reply(rpcError(null, -32700, "That wasn't valid JSON."));
  }
  if (Array.isArray(message) || typeof message !== "object" || message === null) {
    return reply(rpcError(null, -32600, "Send one JSON-RPC message at a time."));
  }
  // Notifications have no id and need no answer.
  if (message.id === undefined) return new Response(null, { status: 202 });
  return reply(await answer(message, db));
}

async function answer(message, db) {
  const { id, method, params = {} } = message;
  if (method === "initialize") {
    const asked = params.protocolVersion;
    return rpcResult(id, {
      protocolVersion: PROTOCOL_VERSIONS.includes(asked) ? asked : PROTOCOL_VERSIONS[0],
      capabilities: { tools: { listChanged: false } },
      serverInfo: { name: "next-up", title: "Next Up", version: "1.0.0" },
      instructions: INSTRUCTIONS,
    });
  }
  if (method === "ping") return rpcResult(id, {});
  if (method === "tools/list") return rpcResult(id, { tools: TOOLS });
  if (method === "tools/call") {
    const tool = TOOLS.find((t) => t.name === params.name);
    if (!tool) return rpcError(id, -32602, `Unknown tool: ${params.name}`);
    try {
      const result = await runTool(tool.name, params.arguments || {}, db);
      return rpcResult(id, { content: [{ type: "text", text: JSON.stringify(result, null, 1) }] });
    } catch (error) {
      // A tool problem goes back to Claude as a readable result, so it can
      // adjust and try again, rather than as a protocol error.
      return rpcResult(id, { content: [{ type: "text", text: error.message }], isError: true });
    }
  }
  return rpcError(id, -32601, `Unknown method: ${method}`);
}

function limitOf(args) {
  const limit = args.limit === undefined ? PICKS_SHOWN : Number(args.limit);
  if (!Number.isInteger(limit) || limit < 1 || limit > 25) throw new Error("limit must be a whole number from 1 to 25.");
  return limit;
}

function kindOf(args) {
  if (args.kind === undefined || args.kind === null) return null;
  if (!KINDS.includes(args.kind)) throw new Error("kind must be tv or movie.");
  return args.kind;
}

export async function runTool(name, args, db) {
  if (name === "get_tonights_picks") {
    const body = await picks(db, kindOf(args), args.filter || null, limitOf(args));
    return { picks: body.picks.map(forClaude), note: body.message };
  }
  if (name === "search_catalog") return { results: await search(db, args, kindOf(args), limitOf(args)) };
  if (name === "get_surprises") return { surprises: (await surprises(db, kindOf(args), limitOf(args))).map(forClaude) };
  if (name === "get_my_taste") return taste(db);
  if (name === "get_my_list") return { my_list: (await watchlist(db)).items.map(forClaude) };
  if (name === "save_to_my_list") {
    const title = await findTitle(db, args);
    await db.batch([
      saveTitle(db, title),
      db.prepare("INSERT OR IGNORE INTO watchlist (viewer, kind, tmdb_id, added_at) VALUES (?, ?, ?, ?)")
        .bind(VIEWER, title.kind, title.tmdb_id, new Date().toISOString()),
    ]);
    return { saved: title.title };
  }
  if (name === "rate_title") {
    if (!RATINGS.includes(args.rating)) throw new Error("rating must be loved, liked, meh or bailed.");
    const title = await findTitle(db, args);
    await db.batch([
      saveTitle(db, title),
      db.prepare("INSERT OR REPLACE INTO ratings (viewer, kind, tmdb_id, rating, rated_at) VALUES (?, ?, ?, ?, ?)")
        .bind(VIEWER, title.kind, title.tmdb_id, args.rating, new Date().toISOString()),
      db.prepare("DELETE FROM watchlist WHERE viewer = ? AND kind = ? AND tmdb_id = ?")
        .bind(VIEWER, title.kind, title.tmdb_id),
    ]);
    return { rated: title.title, rating: args.rating };
  }
  throw new Error(`Unknown tool: ${name}`);
}

// Up to six words; every word must appear somewhere in the title, genres,
// keywords or description. Filters narrow by service, year and movie length.
// Best scored first.
// Titles already saved to My list are left out, the same as in tonight's picks.
function yearOf(args, key) {
  if (args[key] === undefined || args[key] === null) return null;
  const year = Number(args[key]);
  if (!Number.isInteger(year) || year < 1900 || year > 2100) throw new Error(`${key} must be a year, such as 1989.`);
  return year;
}

async function search(db, args, kind, limit) {
  const words = String(args.query || "").toLowerCase().split(/\s+/).filter(Boolean).slice(0, 6);
  const service = args.service ? String(args.service).trim() : null;
  const yearMin = yearOf(args, "year_min");
  const yearMax = yearOf(args, "year_max");
  const maxMinutes = args.max_minutes === undefined || args.max_minutes === null ? null : Number(args.max_minutes);
  if (maxMinutes !== null && (!Number.isInteger(maxMinutes) || maxMinutes < 1)) throw new Error("max_minutes must be a whole number of minutes.");
  if (!words.length && !service && yearMin === null && yearMax === null && maxMinutes === null) {
    throw new Error("query needs at least one word, unless you use a filter.");
  }
  const match = "(LOWER(c.title) LIKE ? OR LOWER(COALESCE(td.genres, '')) LIKE ? OR LOWER(COALESCE(td.keywords, '')) LIKE ? OR LOWER(COALESCE(td.overview, '')) LIKE ?)";
  const params = words.flatMap((w) => Array(4).fill(`%${w}%`));
  // Length is stored as text like "1h 34m", so it's filtered after the query,
  // which then has to fetch more rows to have enough left over.
  const fetchLimit = maxMinutes === null ? limit : 300;
  const { results } = await db.prepare(
    `SELECT c.kind, c.tmdb_id, c.title, c.year, ${SCORES},
            td.genres, td.overview, td.length,
            (SELECT GROUP_CONCAT(a.service, ', ') FROM availability a WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id) AS services,
            (SELECT r.rating FROM ratings r WHERE r.viewer = ? AND r.kind = c.kind AND r.tmdb_id = c.tmdb_id) AS my_rating
     FROM catalog c LEFT JOIN title_details td ON td.kind = c.kind AND td.tmdb_id = c.tmdb_id
     WHERE EXISTS (SELECT 1 FROM availability a WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id
                   AND (? IS NULL OR LOWER(a.service) = LOWER(?)))
       AND (? IS NULL OR c.kind = ?)
       AND (? IS NULL OR CAST(c.year AS INTEGER) >= ?)
       AND (? IS NULL OR CAST(c.year AS INTEGER) <= ?)
       AND (? IS NULL OR c.kind = 'movie')
       AND NOT EXISTS (SELECT 1 FROM watchlist w WHERE w.viewer = ? AND w.kind = c.kind AND w.tmdb_id = c.tmdb_id)
       ${words.map(() => `AND ${match}`).join(" ")}
     ORDER BY COALESCE(c.rt_score, c.imdb_score, c.metacritic_score, 0) DESC
     LIMIT ?`,
  ).bind(VIEWER, service, service, kind, kind, yearMin, yearMin, yearMax, yearMax, maxMinutes, VIEWER, ...params, fetchLimit).all();
  const fits = maxMinutes === null ? results
    : results.filter((row) => minutesOf(row.length) !== null && minutesOf(row.length) <= maxMinutes);
  return fits.slice(0, limit).map((row) => forClaude({ ...row, scores: scoreText(row) }));
}

async function taste(db) {
  const { counts, taste: steering, disliked_genres: dislikedGenres, reasons } = await profile(db);
  const { results } = await db.prepare(
    `SELECT t.title, r.rating FROM ratings r JOIN titles t ON t.kind = r.kind AND t.tmdb_id = r.tmdb_id
     WHERE r.viewer = ? AND r.rating IN ('meh', 'bailed') ORDER BY r.rated_at DESC LIMIT 50`,
  ).bind(VIEWER).all();
  return {
    counts,
    loved: steering.filter((t) => t.rating === "loved").map((t) => t.title),
    liked: steering.filter((t) => t.rating === "liked").map((t) => t.title),
    meh: results.filter((r) => r.rating === "meh").map((r) => r.title),
    bailed: results.filter((r) => r.rating === "bailed").map((r) => r.title),
    turned_down_genres: dislikedGenres,
    says_they_like: reasons.map((r) => r.label),
  };
}

async function findTitle(db, args) {
  const kind = kindOf(args);
  if (!kind || !Number.isInteger(args.tmdb_id)) throw new Error("Give kind (tv or movie) and tmdb_id from another tool's result.");
  const row = await db.prepare(
    `SELECT kind, tmdb_id, title, year, poster_url FROM titles WHERE kind = ?1 AND tmdb_id = ?2
     UNION ALL SELECT kind, tmdb_id, title, year, NULL FROM catalog WHERE kind = ?1 AND tmdb_id = ?2 LIMIT 1`,
  ).bind(kind, args.tmdb_id).first();
  if (!row) throw new Error("That title isn't in Next Up. Use an id from get_tonights_picks or search_catalog.");
  return row;
}

// Only the fields that help Claude answer, with empty ones left out.
function forClaude(row) {
  const keep = ["kind", "tmdb_id", "title", "year", "services", "length", "genres", "overview", "style", "why", "reason", "scores", "awards",
    "my_rating", "leaving_date", "trailer_url", "imdb_url"];
  return Object.fromEntries(keep.filter((k) => row[k] != null && row[k] !== "").map((k) => [k, row[k]]));
}

function rpcResult(id, result) {
  return { jsonrpc: "2.0", id, result };
}

function rpcError(id, code, message) {
  return { jsonrpc: "2.0", id, error: { code, message } };
}

function reply(body) {
  return new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
}

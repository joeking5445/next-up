// Tests for Ask Next Up. A fake Claude stands in for the real API, so these
// never call it and never cost anything.

import { test } from "node:test";
import assert from "node:assert/strict";
import { ASK_TOOLS, MAX_STEPS, MOST_TITLES, ask, parseAnswer, validateQuestion } from "../src/ask.js";
import { fakeD1 } from "./d1.js";

function seeded() {
  const db = fakeD1();
  db.sqlite.exec(`
    INSERT INTO catalog (kind, tmdb_id, title, year, rt_score, imdb_score) VALUES
      ('tv', 1, 'Quarterback', '2023', 100, 82), ('movie', 2, 'Summer of Soul', '2021', 99, 80);
    INSERT INTO availability VALUES ('tv', 1, 'Netflix'), ('movie', 2, 'Hulu');
    INSERT INTO title_details (kind, tmdb_id, overview, genres, keywords, length, imdb_id, fetched_at) VALUES
      ('movie', 2, 'A lost concert film from 1969.', 'Documentary, Music', 'concert', '1h 58m', 'tt11422728', 'x');
    INSERT INTO titles VALUES ('movie', 2, 'Summer of Soul', '2021', 'https://image.tmdb.org/p.jpg');
  `);
  return db;
}

// Plays back Claude's replies in order and keeps every request it was sent.
function fakeClaude(...replies) {
  const sent = [];
  const fetchFn = async (url, options) => {
    sent.push({ url, headers: options.headers, body: JSON.parse(options.body) });
    const next = replies[Math.min(sent.length, replies.length) - 1];
    return new Response(JSON.stringify(next.body ?? next), { status: next.status ?? 200 });
  };
  return { fetchFn, sent };
}

const usage = { input_tokens: 1000, output_tokens: 100 };
const toolUse = (name, input) => ({ stop_reason: "tool_use", usage, content: [{ type: "tool_use", id: "t1", name, input }] });
const final = (text) => ({ stop_reason: "end_turn", usage, content: [{ type: "text", text }] });

test("runs the tools Claude asks for, then shows only titles a tool returned", async () => {
  const answer = JSON.stringify({
    message: "Here's a music doc you'll like.",
    titles: [
      { kind: "movie", tmdb_id: 2, why: "A concert film, like the music docs you loved" },
      { kind: "movie", tmdb_id: 777, why: "Made up by Claude" },
      { kind: "movie", tmdb_id: 2, why: "A repeat" },
    ],
  });
  const claude = fakeClaude(toolUse("search_catalog", { query: "music documentary" }), final(answer));
  const result = await ask("a music doc", seeded(), "test-key", claude.fetchFn);

  assert.equal(result.message, "Here's a music doc you'll like.");
  assert.deepEqual(result.titles.map((t) => t.title), ["Summer of Soul"]);
  const card = result.titles[0];
  assert.equal(card.services, "Hulu");
  assert.equal(card.poster_url, "https://image.tmdb.org/p.jpg");
  assert.equal(card.scores, "RT critics 99%, RT audience: not checked yet, IMDb 8.0");
  assert.equal(card.imdb_url, "https://www.imdb.com/title/tt11422728/");
  assert.equal(card.reason, "A concert film, like the music docs you loved");
  assert.deepEqual(result.usage, { input_tokens: 2000, output_tokens: 200 });
  assert.equal(result.cost_dollars, 0.0003);

  // The second request carries the search results back to Claude.
  const [first, second] = claude.sent;
  assert.equal(first.url, "https://api.anthropic.com/v1/messages");
  assert.equal(first.headers["x-api-key"], "test-key");
  assert.equal(first.headers["anthropic-version"], "2023-06-01");
  const toolResult = second.body.messages[2].content[0];
  assert.equal(toolResult.type, "tool_result");
  assert.match(toolResult.content, /Summer of Soul/);
});

test("Claude only gets tools that read, never save or rate", () => {
  assert.deepEqual(ASK_TOOLS.map((t) => t.name), ["get_tonights_picks", "search_catalog", "get_surprises", "get_my_taste", "get_my_list"]);
  assert.ok(ASK_TOOLS.every((t) => t.input_schema && t.description));
});

test("a title Claude names without looking it up is dropped", async () => {
  const claude = fakeClaude(final(JSON.stringify({ message: "Try this.", titles: [{ kind: "movie", tmdb_id: 2, why: "x" }] })));
  const result = await ask("anything", seeded(), "k", claude.fetchFn);
  assert.deepEqual(result.titles, []);
});

test("caps suggestions at MOST_TITLES", async () => {
  const db = seeded();
  for (let id = 10; id < 20; id++) {
    db.sqlite.exec(`INSERT INTO catalog (kind, tmdb_id, title, rt_score) VALUES ('movie', ${id}, 'Concert ${id}', 90);
                    INSERT INTO availability VALUES ('movie', ${id}, 'Netflix');`);
  }
  const titles = Array.from({ length: 10 }, (_, i) => ({ kind: "movie", tmdb_id: 10 + i, why: "x" }));
  const claude = fakeClaude(toolUse("search_catalog", { query: "concert", limit: 25 }), final(JSON.stringify({ message: "", titles })));
  const result = await ask("concerts", db, "k", claude.fetchFn);
  assert.equal(result.titles.length, MOST_TITLES);
});

test("a tool error goes back to Claude so it can try again", async () => {
  const claude = fakeClaude(toolUse("search_catalog", { query: "" }), final("{}"));
  await ask("x", seeded(), "k", claude.fetchFn);
  const result = claude.sent[1].body.messages[2].content[0];
  assert.equal(result.is_error, true);
  assert.match(result.content, /at least one word/);
});

test("stops after MAX_STEPS calls, and the last one must answer", async () => {
  const claude = fakeClaude(toolUse("get_my_taste", {}));
  await assert.rejects(ask("x", seeded(), "k", claude.fetchFn), /couldn't settle/);
  assert.equal(claude.sent.length, MAX_STEPS);
  assert.deepEqual(claude.sent.at(-1).body.tool_choice, { type: "none" });
  assert.equal(claude.sent[0].body.tool_choice, undefined);
});

test("API problems become plain-English messages", async () => {
  const cases = [
    [{ status: 401, body: { error: { message: "invalid x-api-key" } } }, /API key didn't work/],
    [{ status: 400, body: { error: { message: "Your credit balance is too low" } } }, /credit has run out/],
    [{ status: 529, body: { error: { message: "Overloaded" } } }, /busy/],
  ];
  for (const [reply, message] of cases) {
    await assert.rejects(ask("x", seeded(), "k", fakeClaude(reply).fetchFn), message);
  }
});

test("reads JSON even inside a code fence, and falls back to plain words", () => {
  const fenced = parseAnswer('```json\n{"message": "Hi", "titles": [{"kind": "tv", "tmdb_id": 1, "why": "w"}, {"kind": "x", "tmdb_id": 2}]}\n```');
  assert.deepEqual(fenced, { message: "Hi", titles: [{ kind: "tv", tmdb_id: 1, why: "w" }] });
  assert.deepEqual(parseAnswer("Just watch Quarterback."), { message: "Just watch Quarterback.", titles: [] });
});

test("questions must be short and not empty", () => {
  assert.equal(validateQuestion("  a funny show  "), "a funny show");
  assert.throws(() => validateQuestion("   "), /Type what/);
  assert.throws(() => validateQuestion("x".repeat(301)), /under 300/);
  assert.throws(() => validateQuestion(42), /Type what/);
});

test("titles from get_surprises can be shown (the second Ask eval found they were dropped)", async () => {
  const db = seeded();
  db.sqlite.exec("INSERT INTO picks (list, position, kind, tmdb_id, title, score) VALUES ('all', 60, 'movie', 2, 'Summer of Soul', 1)");
  const answer = JSON.stringify({ message: "A surprise.", titles: [{ kind: "movie", tmdb_id: 2, why: "Something different" }] });
  const claude = fakeClaude(toolUse("get_surprises", {}), final(answer));
  const result = await ask("surprise me", db, "k", claude.fetchFn);
  assert.deepEqual(result.titles.map((t) => t.title), ["Summer of Soul"]);
});

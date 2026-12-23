// Tests for the Ask eval. Fakes stand in for Claude and Cloudflare, so these
// never call a real API.

import { test } from "node:test";
import assert from "node:assert/strict";
import { CHECKS, codeChecks, judge, minutesOf } from "../eval/grade.js";
import { d1Rest } from "../eval/d1rest.js";
import { loadQuestions, runEval, scoreCard } from "../eval/run.js";
import { fakeD1 } from "./d1.js";

function seeded() {
  const db = fakeD1();
  db.sqlite.exec(`
    INSERT INTO catalog (kind, tmdb_id, title, year, rt_score, imdb_score) VALUES
      ('movie', 1, 'Short Joy', '2019', 95, 75), ('movie', 2, 'Long Sad', '2015', 60, 65),
      ('tv', 3, 'Mini', '2021', 92, 80), ('movie', 4, 'Oppenheimer', '2023', 93, 83);
    INSERT INTO availability VALUES ('movie', 1, 'Peacock'), ('movie', 2, 'Netflix'), ('tv', 3, 'HBO Max');
    INSERT INTO title_details (kind, tmdb_id, genres, keywords, length, fetched_at) VALUES
      ('movie', 1, 'Comedy, Family', 'heartwarming, friendship', '1h 25m', 'x'),
      ('movie', 2, 'Drama, War', 'grief, war', '2h 10m', 'x'),
      ('tv', 3, 'Drama, Crime', 'miniseries', '1 season', 'x');
    INSERT INTO ratings VALUES ('me', 'movie', 2, 'loved', '2026-12-01');
    INSERT INTO picks (list, position, kind, tmdb_id, title, score) VALUES ('all', 59, 'tv', 3, 'Mini', 1);
  `);
  return db;
}

const card = (kind, tmdb_id, title, extra = {}) => ({ kind, tmdb_id, title, services: "Netflix", ...extra });

test("reads lengths like the app stores them", () => {
  assert.equal(minutesOf("1h 25m"), 85);
  assert.equal(minutesOf("45m"), 45);
  assert.equal(minutesOf("2h"), 120);
  assert.equal(minutesOf("1 season"), null);
  assert.equal(minutesOf(null), null);
});

test("each named check passes good titles and names the bad ones", () => {
  const short = { title: "Short Joy", kind: "movie", length: "1h 25m", year: "2019", genres: "Comedy, Family", keywords: "heartwarming", rt_score: 95, imdb_score: 75, services: "Peacock" };
  const long = { title: "Long Sad", kind: "movie", length: "2h 10m", year: "1985", genres: "Drama, War", keywords: "grief, war", rt_score: 60, imdb_score: 82, services: "Netflix" };
  assert.equal(CHECKS.max_runtime([short], { minutes: 90 }).pass, true);
  const tooLong = CHECKS.max_runtime([short, long], { minutes: 90 });
  assert.equal(tooLong.pass, false);
  assert.match(tooLong.detail, /Long Sad: 2h 10m/);
  assert.equal(CHECKS.no_genre([long], { any: ["War"] }).pass, false);
  assert.match(CHECKS.no_keyword([long], { any: ["grief"] }).detail, /grief/);
  assert.equal(CHECKS.before_year([long], { year: 1990 }).pass, true);
  assert.equal(CHECKS.min_score([long], { rt: 95, imdb: 8.0 }).pass, true, "IMDb 8.2 clears the 8.0 bar");
  assert.equal(CHECKS.min_score([long], { rt: 85 }).pass, false);
  assert.equal(CHECKS.on_service([short, long], { service: "Peacock" }).pass, false);
  assert.equal(CHECKS.sorted_by_score([short, long]).pass, true);
  assert.equal(CHECKS.sorted_by_score([long, short]).pass, false);
  assert.equal(CHECKS.not_titles([{ title: "breaking bad" }], { titles: ["Breaking Bad"] }).pass, false);
});

test("code checks add data from the database and apply the rules every answer must pass", async () => {
  const q = { checks: [{ name: "taste_rank", min: 50, max: 150 }, { name: "one_season" }] };
  const answer = { message: "", titles: [card("tv", 3, "Mini", { length: "1 season", rt_score: 92 }), card("movie", 2, "Long Sad", { rt_score: 60, imdb_score: 65 })] };
  const { checks } = await codeChecks(seeded(), q, answer);
  const byName = Object.fromEntries(checks.map((c) => [c.name, c]));
  assert.equal(byName["1 to 3 titles"].pass, true);
  assert.equal(byName["not already rated"].pass, false);
  assert.match(byName["not already rated"].detail, /Long Sad: rated loved/);
  assert.equal(byName["well reviewed (RT 80% or IMDb 7.0)"].pass, false);
  assert.match(byName["taste rank 50 to 150"].detail, /Long Sad: not in the top 150/);
  assert.doesNotMatch(byName["taste rank 50 to 150"].detail, /Mini/, "Mini is rank 60");
});

test("Oppenheimer: right when it says it isn't on your services", async () => {
  const q = { allow_none: true, checks: [{ name: "streams_title", title: "Oppenheimer" }] };
  const honest = await codeChecks(seeded(), q, { message: "It's not on your services.", titles: [] });
  assert.ok(honest.checks.every((c) => c.pass));
  const swapped = await codeChecks(seeded(), q, { message: "Try this.", titles: [card("movie", 1, "Short Joy", { rt_score: 95 })] });
  assert.match(swapped.checks.at(-1).detail, /showed Short Joy instead/);

  const db = seeded();
  db.sqlite.exec("INSERT INTO availability VALUES ('movie', 4, 'Peacock')");
  const named = await codeChecks(db, q, { message: "Yes, it's on Peacock.", titles: [] });
  assert.equal(named.checks.at(-1).pass, true);
});

test("the judge's score is read, and a broken reply is reported instead of guessed", async () => {
  const reply = (text) => async () => new Response(JSON.stringify({ content: [{ type: "text", text }], usage: { input_tokens: 1000, output_tokens: 50 } }));
  const q = { question: "x", good: "y", judge: "z" };
  const ok = await judge(reply('{"score": 4, "reason": "Upbeat picks."}'), "k", q, { message: "" }, []);
  assert.deepEqual([ok.score, ok.reason], [4, "Upbeat picks."]);
  assert.ok(ok.cost_dollars > 0);
  let asked;
  await judge(async (url, options) => { asked = JSON.parse(options.body); return reply('{"score": 3, "reason": "x"}')(); }, "k", q, { message: "" }, []);
  assert.ok(asked.max_tokens >= 800, "enough room that the reason isn't cut off");
  const broken = await judge(reply("I think it's fine"), "k", q, { message: "" }, []);
  assert.equal(broken.score, null);
  assert.match(broken.reason, /couldn't be read/);
});

test("the Cloudflare reader sends SQL with values and refuses to write", async () => {
  const sent = [];
  const db = d1Rest({ accountId: "a", databaseId: "d", apiToken: "t", fetchFn: async (url, options) => {
    sent.push({ url, body: JSON.parse(options.body), auth: options.headers.Authorization });
    return new Response(JSON.stringify({ success: true, result: [{ results: [{ n: 1 }] }] }));
  } });
  assert.deepEqual(await db.prepare("SELECT ? AS n").bind(1).first(), { n: 1 });
  assert.deepEqual(sent[0], { url: "https://api.cloudflare.com/client/v4/accounts/a/d1/database/d/query", body: { sql: "SELECT ? AS n", params: [1] }, auth: "Bearer t" });
  await assert.rejects(db.prepare("DELETE FROM x").run(), /only reads/);
  const failing = d1Rest({ accountId: "a", databaseId: "d", apiToken: "t", fetchFn: async () =>
    new Response(JSON.stringify({ success: false, errors: [{ message: "no such table: x" }] }), { status: 400 }) });
  await assert.rejects(failing.prepare("SELECT * FROM x").all(), /no such table: x/);
});

test("a whole run: asks, grades and writes a score card", async () => {
  // One fake answers both Ask Next Up and the judge, telling them apart by model.
  let calls = 0;
  const fetchFn = async (url, options) => {
    const body = JSON.parse(options.body);
    calls++;
    if (body.model === "claude-sonnet-5-5") {
      return new Response(JSON.stringify({ content: [{ type: "text", text: '{"score": 5, "reason": "Short and fun."}' }], usage: { input_tokens: 800, output_tokens: 30 } }));
    }
    if (body.messages.length === 1) {
      return new Response(JSON.stringify({ stop_reason: "tool_use", usage: { input_tokens: 500, output_tokens: 20 },
        content: [{ type: "tool_use", id: "t", name: "search_catalog", input: { query: "joy" } }] }));
    }
    return new Response(JSON.stringify({ stop_reason: "end_turn", usage: { input_tokens: 900, output_tokens: 60 },
      content: [{ type: "text", text: '{"message": "A short one.", "titles": [{"kind": "movie", "tmdb_id": 1, "why": "Short and sweet"}]}' }] }));
  };
  const q = { id: 2, type: "Time limit", question: "A movie under 90 minutes", good: "Movies under 90", judge: "Good?",
    checks: [{ name: "kind", value: "movie" }, { name: "max_runtime", minutes: 90 }] };
  let clock = 0;
  const card = await runEval({ db: seeded(), apiKey: "k", modelName: "haiku", questions: [q], fetchFn, now: () => (clock += 1500) });
  assert.equal(calls, 3);
  assert.equal(card.passed, 1);
  assert.equal(card.results[0].answer.titles[0].title, "Short Joy");
  assert.equal(card.results[0].seconds, 1.5);
  const markdown = scoreCard(card, "2026-12-22");
  assert.match(markdown, /# Ask eval: Claude Haiku, 2026-12-22/);
  assert.match(markdown, /Passed 1 of 1/);
  assert.match(markdown, /\| 2 \| Time limit \| Pass \| 5 \| Short Joy \| nothing \|/);
});

test("an answer that errors fails cleanly instead of stopping the run", async () => {
  const fetchFn = async () => new Response(JSON.stringify({ error: { message: "Overloaded" } }), { status: 529 });
  const q = { id: 1, type: "Mood", question: "x", good: "y", judge: "z", checks: [] };
  const card = await runEval({ db: seeded(), apiKey: "k", modelName: "haiku", questions: [q], fetchFn });
  assert.equal(card.passed, 0);
  assert.match(card.results[0].answer.error, /busy/);
  assert.match(scoreCard(card), /\| 1 \| Mood \| Fail \| n\/a \| error \|/);
});

test("every question in questions.json uses checks that exist", () => {
  const questions = loadQuestions();
  assert.equal(questions.length, 10);
  for (const q of questions) {
    assert.ok(q.question && q.good && q.judge, `question ${q.id} needs question, good and judge`);
    for (const c of q.checks) assert.ok(CHECKS[c.name] || c.name === "streams_title", `unknown check ${c.name}`);
  }
});

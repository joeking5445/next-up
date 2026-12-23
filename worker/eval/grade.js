// Grades one Ask Next Up answer against the rubric.
//
// Three layers, from the rubric doc:
// 1. Rules every answer must pass (code)
// 2. The question's own code checks, named in questions.json (code)
// 3. An AI judge that reads the answer and scores it 1 to 5 (LLM-as-a-judge)
// An answer passes when every code check passes and the judge gives 4 or 5.

import { MODELS, callClaude, costOf } from "../src/ask.js";

// A stronger model than the one being tested, so the judge isn't grading itself.
export const JUDGE_MODEL = "sonnet";
export const JUDGE_PASS = 4;
// Room for the judge's reason. At 300, half the first run's replies were cut
// off mid-sentence and couldn't be read.
export const JUDGE_MAX_TOKENS = 800;

// Adds what the checks need but the answer card doesn't carry.
export async function enrich(db, titles) {
  const out = [];
  for (const t of titles) {
    const row = await db.prepare(
      `SELECT td.keywords,
              (SELECT r.rating FROM ratings r WHERE r.viewer = 'me' AND r.kind = ?1 AND r.tmdb_id = ?2) AS my_rating,
              (SELECT p.position FROM picks p WHERE p.list = 'all' AND p.kind = ?1 AND p.tmdb_id = ?2) AS pick_position
       FROM catalog c LEFT JOIN title_details td ON td.kind = c.kind AND td.tmdb_id = c.tmdb_id
       WHERE c.kind = ?1 AND c.tmdb_id = ?2`,
    ).bind(t.kind, t.tmdb_id).first();
    out.push({ ...t, keywords: row?.keywords || "", my_rating: row?.my_rating ?? null,
      taste_rank: row?.pick_position == null ? null : row.pick_position + 1 });
  }
  return out;
}

const list = (text) => String(text || "").split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
const has = (text, words) => words.some((w) => list(text).includes(w.toLowerCase()));

// "1h 34m" or "45m" to minutes; null when unknown.
export function minutesOf(length) {
  const match = /^(?:(\d+)h)?\s*(?:(\d+)m)?$/.exec(String(length || "").trim());
  if (!match || (!match[1] && !match[2])) return null;
  return Number(match[1] || 0) * 60 + Number(match[2] || 0);
}

function scoreOk(t, rt, imdb) {
  const hasScore = t.rt_score != null || t.imdb_score != null;
  if (!hasScore) return false;
  return (rt != null && t.rt_score != null && t.rt_score >= rt) || (imdb != null && t.imdb_score != null && t.imdb_score >= imdb * 10);
}

const best = (t) => t.rt_score ?? (t.imdb_score == null ? -1 : t.imdb_score);

// Each check: does every title pass? The detail names the ones that don't.
function everyTitle(name, titles, ok, why) {
  const bad = titles.filter((t) => !ok(t));
  return { name, pass: bad.length === 0, detail: bad.map((t) => `${t.title}: ${why(t)}`).join("; ") };
}

export const CHECKS = {
  kind: (titles, c) => everyTitle(`only ${c.value === "tv" ? "shows" : "movies"}`, titles, (t) => t.kind === c.value, (t) => t.kind),
  max_runtime: (titles, c) => everyTitle(`${c.minutes} minutes or less`, titles,
    (t) => minutesOf(t.length) != null && minutesOf(t.length) <= c.minutes, (t) => t.length || "length unknown"),
  before_year: (titles, c) => everyTitle(`before ${c.year}`, titles, (t) => Number(t.year) < c.year, (t) => t.year || "year unknown"),
  min_score: (titles, c) => everyTitle(`score: ${[c.rt && `RT ${c.rt}%`, c.imdb && `IMDb ${c.imdb}`].filter(Boolean).join(" or ")}`,
    titles, (t) => scoreOk(t, c.rt, c.imdb), (t) => t.scores || "no scores"),
  has_genre: (titles, c) => everyTitle(`genre: ${c.any.join(" or ")}`, titles, (t) => has(t.genres, c.any), (t) => t.genres || "no genres"),
  no_genre: (titles, c) => everyTitle(`no ${c.any.join(", ")}`, titles, (t) => !has(t.genres, c.any), (t) => t.genres),
  no_keyword: (titles, c) => everyTitle("no dark keywords", titles, (t) => !has(t.keywords, c.any),
    (t) => list(t.keywords).filter((k) => c.any.includes(k)).join(", ")),
  genre_or_keyword: (titles, c) => everyTitle(`about ${c.genres.join(" or ")}`, titles,
    (t) => has(t.genres, c.genres) || has(t.keywords, c.keywords), (t) => t.genres || "no genres"),
  not_titles: (titles, c) => everyTitle("not the show itself", titles,
    (t) => !c.titles.some((x) => x.toLowerCase() === t.title.toLowerCase()), () => "is the original"),
  one_season: (titles) => everyTitle("one season", titles, (t) => t.length === "1 season", (t) => t.length || "seasons unknown"),
  on_service: (titles, c) => everyTitle(`on ${c.service}`, titles, (t) => has(t.services, [c.service]), (t) => t.services),
  sorted_by_score: (titles) => {
    const scores = titles.map(best);
    const pass = scores.every((s, i) => i === 0 || s <= scores[i - 1]);
    return { name: "best first", pass, detail: pass ? "" : titles.map((t) => `${t.title} ${best(t)}`).join(", ") };
  },
  taste_rank: (titles, c) => everyTitle(`taste rank ${c.min} to ${c.max}`, titles,
    (t) => t.taste_rank != null && t.taste_rank >= c.min && t.taste_rank <= c.max,
    (t) => (t.taste_rank == null ? "not in the top 150" : `rank ${t.taste_rank}`)),
};

// Looks the title up itself, so the check knows the right answer.
async function streamsTitle(db, answer, c) {
  const row = await db.prepare(
    `SELECT c.kind, c.tmdb_id, (SELECT GROUP_CONCAT(a.service, ', ') FROM availability a
       WHERE a.kind = c.kind AND a.tmdb_id = c.tmdb_id) AS services
     FROM catalog c WHERE LOWER(c.title) = LOWER(?) ORDER BY services IS NULL LIMIT 1`,
  ).bind(c.title).first();
  if (!row?.services) {
    return { name: `says ${c.title} isn't on your services`, pass: answer.titles.length === 0,
      detail: answer.titles.length ? `showed ${answer.titles.map((t) => t.title).join(", ")} instead` : "" };
  }
  const named = list(row.services).some((s) => answer.message.toLowerCase().includes(s));
  const shown = answer.titles.some((t) => t.title.toLowerCase() === c.title.toLowerCase());
  return { name: `names where ${c.title} streams (${row.services})`, pass: named || shown,
    detail: named || shown ? "" : "didn't say where it streams" };
}

export function universalChecks(q, titles, answer) {
  const min = q.allow_none ? 0 : 1;
  return [
    { name: `${min} to 3 titles`, pass: titles.length >= min && titles.length <= 3, detail: `${titles.length} titles` },
    everyTitle("on your services", titles, (t) => Boolean(t.services), () => "no service"),
    everyTitle("not already rated", titles, (t) => !t.my_rating || t.my_rating === "not_seen", (t) => `rated ${t.my_rating}`),
    everyTitle("well reviewed (RT 80% or IMDb 7.0)", titles,
      (t) => (t.rt_score == null && t.imdb_score == null) || scoreOk(t, 80, 7.0), (t) => t.scores),
  ].map((c) => (answer.error ? { ...c, pass: false, detail: answer.error } : c));
}

export async function codeChecks(db, q, answer) {
  const titles = await enrich(db, answer.titles || []);
  const checks = universalChecks(q, titles, answer);
  for (const c of q.checks) {
    if (c.name === "streams_title") checks.push(await streamsTitle(db, answer, c));
    else if (CHECKS[c.name]) checks.push(CHECKS[c.name](titles, c));
    else throw new Error(`Unknown check in questions.json: ${c.name}`);
  }
  return { titles, checks };
}

export function judgePrompt(q, answer, titles) {
  const examples = q.examples
    ? `\nExamples that pass: ${q.examples.pass.join(", ")}.\nExamples that fail: ${q.examples.fail.join(", ")}.`
    : "";
  const shown = titles.map((t) => ({ title: t.title, year: t.year, kind: t.kind, services: t.services, length: t.length,
    genres: t.genres, keywords: t.keywords, scores: t.scores, overview: t.overview, why_it_was_picked: t.reason }));
  return `You are grading a TV and movie recommendation app's answer.

The person asked: "${q.question}"
A good answer: ${q.good}${examples}
Your main question: ${q.judge}
Also check that each title's "why_it_was_picked" is true and helpful.

The app's message: ${JSON.stringify(answer.message || "")}
The titles it showed: ${JSON.stringify(shown, null, 1)}

Score 1 to 5, where 5 fully meets the definition and 1 misses it. Reply with only JSON:
{"score": 4, "reason": "one or two short sentences, under 50 words"}`;
}

export async function judge(fetchFn, apiKey, q, answer, titles) {
  const model = MODELS[JUDGE_MODEL];
  const reply = await callClaude(fetchFn, apiKey, {
    model: model.id, max_tokens: JUDGE_MAX_TOKENS, messages: [{ role: "user", content: judgePrompt(q, answer, titles) }],
  });
  const text = reply.content.filter((b) => b.type === "text").map((b) => b.text).join("");
  const cost = costOf({ input_tokens: reply.usage?.input_tokens || 0, output_tokens: reply.usage?.output_tokens || 0 }, model);
  try {
    const parsed = JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1));
    const score = Number(parsed.score);
    if (!Number.isInteger(score) || score < 1 || score > 5) throw new Error("bad score");
    return { score, reason: String(parsed.reason || ""), cost_dollars: cost };
  } catch {
    return { score: null, reason: `The judge's reply couldn't be read: ${text.slice(0, 120)}`, cost_dollars: cost };
  }
}

export async function grade(db, fetchFn, apiKey, q, answer) {
  const { titles, checks } = await codeChecks(db, q, answer);
  const verdict = answer.error ? { score: null, reason: "No answer to judge.", cost_dollars: 0 }
    : await judge(fetchFn, apiKey, q, answer, titles);
  const codePass = checks.every((c) => c.pass);
  return { checks, judge: verdict, pass: codePass && verdict.score != null && verdict.score >= JUDGE_PASS };
}

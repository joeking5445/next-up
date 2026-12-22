// The Ask eval: asks every question in questions.json, grades each answer,
// and writes a score card. Run from the Actions tab ("Ask eval"), or:
//   node worker/eval/run.js haiku
// It reads the live database and calls the Claude API (a few cents a run).
// It never changes anything.

import { readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { MODELS, ask } from "../src/ask.js";
import { d1Rest } from "./d1rest.js";
import { JUDGE_MODEL, JUDGE_PASS, grade } from "./grade.js";

export function loadQuestions() {
  return JSON.parse(readFileSync(new URL("./questions.json", import.meta.url), "utf8")).questions;
}

export async function runEval({ db, apiKey, modelName, questions, fetchFn = fetch, now = () => Date.now(), log = () => {} }) {
  const results = [];
  for (const q of questions) {
    const started = now();
    let answer;
    try {
      answer = await ask(q.question, db, apiKey, fetchFn, modelName);
    } catch (error) {
      answer = { message: "", titles: [], cost_dollars: 0, error: error.message };
    }
    const seconds = (now() - started) / 1000;
    const graded = await grade(db, fetchFn, apiKey, q, answer);
    results.push({ id: q.id, type: q.type, question: q.question, answer, seconds, ...graded });
    log(`${graded.pass ? "PASS" : "FAIL"}  ${q.id}. ${q.question}`);
  }
  return summarize(results, modelName);
}

export function summarize(results, modelName) {
  const scored = results.filter((r) => r.judge.score != null);
  const sum = (xs) => xs.reduce((a, b) => a + b, 0);
  return {
    model: MODELS[modelName].label,
    judge: MODELS[JUDGE_MODEL].label,
    passed: results.filter((r) => r.pass).length,
    total: results.length,
    average_judge: scored.length ? Number((sum(scored.map((r) => r.judge.score)) / scored.length).toFixed(1)) : null,
    answer_cost: Number(sum(results.map((r) => r.answer.cost_dollars || 0)).toFixed(4)),
    judge_cost: Number(sum(results.map((r) => r.judge.cost_dollars || 0)).toFixed(4)),
    average_seconds: Number((sum(results.map((r) => r.seconds)) / results.length).toFixed(1)),
    results,
  };
}

const cell = (text) => String(text).replace(/\|/g, "/").replace(/\n/g, " ");

export function scoreCard(card, date = new Date().toISOString().slice(0, 10)) {
  const lines = [
    `# Ask eval: ${card.model}, ${date}`,
    "",
    `**Passed ${card.passed} of ${card.total}.** Average judge score ${card.average_judge ?? "n/a"} out of 5 (pass at ${JUDGE_PASS}). ` +
      `Answers cost $${card.answer_cost}, judging cost $${card.judge_cost}. Average answer time ${card.average_seconds} seconds.`,
    "",
    "| # | Type | Result | Judge | Titles | What failed | Cost | Time |",
    "|---|---|---|---|---|---|---|---|",
  ];
  for (const r of card.results) {
    const failed = r.checks.filter((c) => !c.pass).map((c) => (c.detail ? `${c.name} (${c.detail})` : c.name));
    if (r.judge.score != null && r.judge.score < JUDGE_PASS) failed.push(`judge gave ${r.judge.score}`);
    const titles = r.answer.titles.map((t) => t.title).join(", ") || (r.answer.error ? "error" : "none");
    lines.push(`| ${r.id} | ${r.type} | ${r.pass ? "Pass" : "Fail"} | ${r.judge.score ?? "n/a"} | ${cell(titles)} | ${cell(failed.join("; ") || "nothing")} | $${r.answer.cost_dollars} | ${r.seconds.toFixed(1)}s |`);
  }
  lines.push("", `## What the judge (${card.judge}) said`, "");
  for (const r of card.results) lines.push(`- **${r.id}. ${r.question}:** ${cell(r.judge.reason)}`);
  lines.push("", "## What Ask Next Up said", "");
  for (const r of card.results) lines.push(`- **${r.id}.** ${cell(r.answer.error || r.answer.message || "(no message)")}`);
  return lines.join("\n") + "\n";
}

async function main() {
  const modelName = process.argv[2] || "haiku";
  if (!MODELS[modelName]) throw new Error(`Model must be one of: ${Object.keys(MODELS).join(", ")}`);
  const env = process.env;
  for (const name of ["ANTHROPIC_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "D1_DATABASE_ID"]) {
    if (!env[name]) throw new Error(`${name} isn't set.`);
  }
  const db = d1Rest({ accountId: env.CLOUDFLARE_ACCOUNT_ID, databaseId: env.D1_DATABASE_ID, apiToken: env.CLOUDFLARE_API_TOKEN });
  const card = await runEval({ db, apiKey: env.ANTHROPIC_API_KEY, modelName, questions: loadQuestions(), log: console.log });
  const markdown = scoreCard(card);
  console.log("\n" + markdown);
  writeFileSync("ask-eval-results.json", JSON.stringify(card, null, 1));
  writeFileSync("ask-eval-score-card.md", markdown);
  // Shows the score card on the workflow run's page.
  if (env.GITHUB_STEP_SUMMARY) appendFileSync(env.GITHUB_STEP_SUMMARY, markdown);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((error) => {
    console.error(error.message);
    process.exit(1);
  });
}

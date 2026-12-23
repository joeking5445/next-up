// Ask Next Up: type what you're in the mood for, and Claude picks from your
// catalog.
//
// This uses the Claude API (pay per use), not your Claude plan. The website
// sends your question to Claude with the connector's read-only tools. Claude
// asks for a tool ("search for music documentaries"), this file runs it
// against the database and sends back the results, and that repeats until
// Claude answers. Then only titles a tool actually returned are shown, so
// Claude can't suggest something you can't stream.

import { TOOLS, runTool } from "./mcp.js";
import { titleCards } from "./data.js";

// The website uses Haiku, Claude's fastest and cheapest model. The Ask eval
// can try Sonnet too, to see whether a pricier model answers better.
// Prices are dollars per million tokens, to show what each answer cost.
export const MODELS = {
  haiku: { id: "claude-haiku-5-5", label: "Claude Haiku", price: { input: 0.10, output: 0.50 } },
  sonnet: { id: "claude-sonnet-5-5", label: "Claude Sonnet", price: { input: 2, output: 10 } },
};
export const ASK_MODEL = MODELS.haiku.id;

// TRY IT: how many titles each answer suggests. Change it, merge, and ask again.
export const MOST_TITLES = 3;

export const MAX_QUESTION = 300;
// Each step is one call to Claude, so this caps the cost of a question.
export const MAX_STEPS = 4;
const MAX_TOKENS = 1000;

// Only tools that read. Asking never saves or rates anything.
export const ASK_TOOLS = TOOLS.filter((t) => t.annotations.readOnlyHint)
  .map((t) => ({ name: t.name, description: t.description, input_schema: t.inputSchema }));

const SYSTEM = `You help one person choose something to watch tonight, using Next Up, which knows what's streaming on their services, the scores, and their taste.
Always use the tools before answering. get_tonights_picks is already ranked for this person. search_catalog finds moods and topics, and its filters handle a service ("on Peacock"), an era ("before 1990") or a movie length ("under 90 minutes"). get_surprises is for "surprise me". When someone asks for the best of something, keep the titles in score order, highest first. Use get_my_taste when it helps you tailor the answer.
Only suggest titles a tool returned. Never suggest a title they already rated.
Suggest ${MOST_TITLES} titles at most.
When you're done, reply with only this JSON and nothing else:
{"message": "one or two friendly sentences", "titles": [{"kind": "tv or movie", "tmdb_id": 123, "why": "one short line on why it fits them"}]}`;

export function validateQuestion(question) {
  const text = typeof question === "string" ? question.trim() : "";
  if (!text) throw new Error("Type what you're in the mood for.");
  if (text.length > MAX_QUESTION) throw new Error(`Keep it under ${MAX_QUESTION} characters.`);
  return text;
}

export async function ask(question, db, apiKey, fetchFn = fetch, modelName = "haiku") {
  const model = MODELS[modelName];
  if (!model) throw new Error(`Unknown model: ${modelName}`);
  const messages = [{ role: "user", content: question }];
  const seen = new Set();
  const usage = { input_tokens: 0, output_tokens: 0 };

  for (let step = 1; step <= MAX_STEPS; step++) {
    const body = { model: model.id, max_tokens: MAX_TOKENS, system: SYSTEM, tools: ASK_TOOLS, messages };
    // On the last step Claude has to answer with what it has.
    if (step === MAX_STEPS) body.tool_choice = { type: "none" };
    const reply = await callClaude(fetchFn, apiKey, body);
    usage.input_tokens += reply.usage?.input_tokens || 0;
    usage.output_tokens += reply.usage?.output_tokens || 0;

    if (reply.stop_reason !== "tool_use") {
      const text = reply.content.filter((b) => b.type === "text").map((b) => b.text).join("\n");
      return finish(text, seen, db, usage, model);
    }
    messages.push({ role: "assistant", content: reply.content });
    const results = [];
    for (const block of reply.content.filter((b) => b.type === "tool_use")) {
      results.push(await useTool(block, db, seen));
    }
    messages.push({ role: "user", content: results });
  }
  throw new Error("Claude couldn't settle on an answer. Try asking a different way.");
}

async function useTool(block, db, seen) {
  if (!ASK_TOOLS.some((t) => t.name === block.name)) {
    return { type: "tool_result", tool_use_id: block.id, content: `${block.name} isn't available here.`, is_error: true };
  }
  try {
    const result = await runTool(block.name, block.input || {}, db);
    for (const row of [...(result.picks || []), ...(result.results || []), ...(result.surprises || []), ...(result.my_list || [])]) {
      seen.add(`${row.kind}:${row.tmdb_id}`);
    }
    return { type: "tool_result", tool_use_id: block.id, content: JSON.stringify(result) };
  } catch (error) {
    // Claude reads the problem and can try again with better input.
    return { type: "tool_result", tool_use_id: block.id, content: error.message, is_error: true };
  }
}

async function finish(text, seen, db, usage, model) {
  const answer = parseAnswer(text);
  const chosen = [];
  for (const t of answer.titles) {
    const key = `${t.kind}:${t.tmdb_id}`;
    // Drop anything Claude didn't get from a tool, and repeats.
    if (seen.has(key) && !chosen.some((c) => `${c.kind}:${c.tmdb_id}` === key)) chosen.push(t);
  }
  const picked = chosen.slice(0, MOST_TITLES);
  const cards = await titleCards(db, picked);
  const titles = cards.map((card) => ({
    ...card,
    reason: picked.find((p) => p.kind === card.kind && p.tmdb_id === card.tmdb_id)?.why || "",
  }));
  return { message: answer.message, titles, model: model.id, usage, cost_dollars: costOf(usage, model) };
}

// Claude is asked for JSON, but take its words as the message if it isn't.
export function parseAnswer(text) {
  const start = text.indexOf("{");
  const end = text.lastIndexOf("}");
  if (start !== -1 && end > start) {
    try {
      const parsed = JSON.parse(text.slice(start, end + 1));
      const titles = Array.isArray(parsed.titles) ? parsed.titles : [];
      return {
        message: typeof parsed.message === "string" ? parsed.message : "",
        titles: titles.filter((t) => t && ["tv", "movie"].includes(t.kind) && Number.isInteger(t.tmdb_id))
          .map((t) => ({ kind: t.kind, tmdb_id: t.tmdb_id, why: typeof t.why === "string" ? t.why : "" })),
      };
    } catch {
      // Not JSON after all: fall through.
    }
  }
  return { message: text.trim(), titles: [] };
}

export function costOf(usage, model) {
  const cost = (usage.input_tokens * model.price.input + usage.output_tokens * model.price.output) / 1e6;
  return Number(cost.toFixed(5));
}

export async function callClaude(fetchFn, apiKey, body) {
  const response = await fetchFn("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "x-api-key": apiKey, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(friendlyError(response.status, data));
  return data;
}

function friendlyError(status, data) {
  const detail = String(data?.error?.message || "");
  if (status === 401) return "The Claude API key didn't work. Check the ANTHROPIC_API_KEY secret.";
  if (/credit balance/i.test(detail)) return "Your Claude API credit has run out. Add more in the Claude Console.";
  if (status === 429 || status === 529) return "Claude is busy right now. Try again in a minute.";
  return `Claude couldn't answer (error ${status}). ${detail}`.trim();
}

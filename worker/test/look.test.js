// Tests for light and dark mode: both sets of colors are complete, and words
// stay readable on every background they sit on.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const page = readFileSync(new URL("../../next_up/static/index.html", import.meta.url), "utf8");

function palette(selector) {
  const block = page.split(`  ${selector} {`)[1].split("}")[0];
  return Object.fromEntries([...block.matchAll(/--([\w-]+): (#[0-9a-f]+);/gi)].map((m) => [m[1], m[2]]));
}

const light = palette(":root");
const dark = palette(':root[data-look="dark"]');

// How far apart two colors are, by the web accessibility formula (1 to 21).
function contrast(a, b) {
  const [hi, lo] = [a, b].map((hex) => {
    const full = hex.length === 4 ? hex.slice(1).replace(/./g, "$&$&") : hex.slice(1);
    const [r, g, bl] = full.match(/../g).map((pair) => {
      const c = parseInt(pair, 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  }).sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

test("light and dark name the same colors", () => {
  assert.deepEqual(Object.keys(dark), Object.keys(light));
});

const PAIRS = [["text", "bg"], ["text", "card"], ["muted", "bg"], ["muted", "card"], ["text", "bar"], ["muted", "line"],
  ["accent", "bg"], ["accent", "card"], ["accent", "pill"], ["accent", "accent-bg"], ["on-accent", "accent"], ["explore", "bg"],
  ["error", "bg"], ["warn", "card"]];

for (const [name, colors] of [["light", light], ["dark", dark]]) {
  test(`words are readable in ${name} mode`, () => {
    for (const [words, behind] of PAIRS) {
      const score = contrast(colors[words], colors[behind]);
      // 4.5 is the accessibility minimum for small text.
      assert.ok(score >= 4.5, `--${words} on --${behind} is ${score.toFixed(2)}, and needs 4.5`);
    }
  });
}

// The menu is partly see-through, so check its words against the worst thing
// that could scroll behind it: pure black in light mode, white in dark mode.
test("menu words stay readable whatever is behind the menu", () => {
  const share = Number(page.match(/color-mix\(in srgb, var\(--bar\) (\d+)%/)[1]) / 100;
  for (const [colors, behind] of [[light, 0], [dark, 255]]) {
    const bar = colors.bar.length === 4 ? colors.bar.replace(/[0-9a-f]/gi, "$&$&") : colors.bar;
    const mixed = "#" + bar.slice(1).match(/../g)
      .map((pair) => Math.round(parseInt(pair, 16) * share + behind * (1 - share)).toString(16).padStart(2, "0")).join("");
    assert.ok(contrast(colors.text, mixed) >= 4.5, `--text on ${mixed}`);
  }
});

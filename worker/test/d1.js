// A stand-in for Cloudflare D1 in tests: a real SQLite database in memory,
// using Node's built-in SQLite, with the same prepare/bind/all/first/run/batch
// shape the Worker uses.

import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

export function fakeD1() {
  const sqlite = new DatabaseSync(":memory:");
  sqlite.exec(readFileSync(new URL("./schema.sql", import.meta.url), "utf8"));
  const statement = (sql, args = []) => ({
    bind: (...values) => statement(sql, values),
    all: async () => ({ results: sqlite.prepare(sql).all(...args).map((row) => ({ ...row })) }),
    first: async () => {
      const row = sqlite.prepare(sql).get(...args);
      return row ? { ...row } : null;
    },
    run: async () => sqlite.prepare(sql).run(...args),
  });
  return {
    sqlite,
    prepare: (sql) => statement(sql),
    batch: async (statements) => Promise.all(statements.map((s) => s.run())),
  };
}

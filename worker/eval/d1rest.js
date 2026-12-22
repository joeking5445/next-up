// Reads the live D1 database through Cloudflare's API, shaped like the
// Worker's own database object (prepare, bind, all, first), so the eval runs
// the website's real Ask Next Up code against real data. It only reads.

export function d1Rest({ accountId, databaseId, apiToken, fetchFn = fetch }) {
  const url = `https://api.cloudflare.com/client/v4/accounts/${accountId}/d1/database/${databaseId}/query`;
  async function query(sql, params) {
    const response = await fetchFn(url, {
      method: "POST",
      headers: { Authorization: `Bearer ${apiToken}`, "Content-Type": "application/json" },
      body: JSON.stringify({ sql, params }),
    });
    // D1 explains a failed query in the body, even with an error status.
    const payload = await response.json().catch(() => ({}));
    if (!payload.success) {
      const messages = (payload.errors || []).map((e) => e.message).join("; ");
      throw new Error(`D1 query failed: ${messages || `HTTP ${response.status}`}`);
    }
    return payload.result?.[0]?.results || [];
  }
  const statement = (sql, params = []) => ({
    bind: (...values) => statement(sql, values),
    all: async () => ({ results: await query(sql, params) }),
    first: async () => (await query(sql, params))[0] || null,
    run: async () => { throw new Error("The eval only reads the database."); },
  });
  return {
    prepare: (sql) => statement(sql),
    batch: async () => { throw new Error("The eval only reads the database."); },
  };
}

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { provider } from "./explorer-demo.mjs";

test("Pages entry and provider are static under the repository subpath", async () => {
  const read = (name) =>
    readFile(new URL("./public/" + name, import.meta.url), "utf8");
  assert.match(
    await read("index.html"),
    /href=["']?\/keepachangelog-manager\/explorer\//,
  );
  const html = await read("explorer/index.html");
  assert.match(html, /connect-src 'none'/);
  assert.match(html, /src="\.\/app.js"/);
  const js = await read("explorer/app.js");
  assert.match(js, /from "\.\/provider.js"/);
  const sample = await read("explorer/provider.js");
  assert.equal(
    sample,
    await readFile(new URL("./explorer-demo.mjs", import.meta.url), "utf8"),
  );
  assert.doesNotMatch(
    js + sample,
    /\b(fetch|XMLHttpRequest|sessionStorage|localStorage|indexedDB|WebAssembly|sqlite)\b/i,
  );
});
test("sample filters, views and pagination agree", () => {
  const first = provider.query({});
  const next = provider.query({ offset: first.size });
  assert.equal(first.matches, first.tickets.length + next.tickets.length);
  assert.equal(provider.query({ q: "MIDNIGHT" }).matches, 1);
  assert.equal(provider.query({ scope: "archived" }).matches, 3);
  assert.equal(
    provider.query({ component: "fares", scope: "open", priority: "high" })
      .matches,
    1,
  );
  for (const filters of Object.values(provider.views()))
    assert.ok(provider.query(filters).matches > 0);
  assert.equal(
    provider.query({ board: "1", scope: "open" }).tickets[0].priority,
    "urgent",
  );
});
test("draft, edit, archive and reopen return previews without changing sample data", () => {
  const snapshot = provider.query({ summary: 1 });
  const target = snapshot.targets[0];
  const draft = provider.ticket({
    action: "new",
    title: "New idea",
    folder: target.folder,
  });
  assert.match(
    provider.ticket({ ...draft, action: "preview" }).diff,
    /New idea/,
  );
  for (const [scope, transition] of [
    ["closed", "archive"],
    ["archived", "reopen"],
    ["open", ""],
  ]) {
    const row = provider.query({ scope }).tickets[0];
    const original = provider.ticket({ action: "open", path: row.path });
    const result = provider.ticket({
      ...original,
      action: "preview",
      priority: "low",
      transition,
    });
    assert.match(
      result.diff,
      transition === "archive"
        ? /\+.*KATL-Archived/
        : transition === "reopen"
          ? /\+.*accepted/
          : /\+.*Priority/,
    );
    row.title = "Discard";
    assert.deepEqual(
      provider.ticket({ action: "open", path: row.path }),
      original,
    );
  }
  for (const action of ["save", "delete", "insert"])
    assert.throws(() => provider.ticket({ action }), /cannot save/);
  assert.equal(provider.changeView, undefined);
  assert.deepEqual(provider.query({ summary: 1 }), snapshot);
});

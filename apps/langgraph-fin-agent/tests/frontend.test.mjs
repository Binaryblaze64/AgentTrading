import test from "node:test";
import assert from "node:assert/strict";
import {
  escape,
  status,
  json,
  lineChart,
  candleChart,
  request,
  setToken,
  withSelected,
  researchErrorMessage,
} from "../langgraph_fin_agent/frontend/client.js";

test("research failure explains stage and distinguishes timeout from conclusions", () => {
  assert.equal(researchErrorMessage([]), "");
  const text = researchErrorMessage([{ stage: "supervisor", code: "timeout" }]);
  assert.match(text, /supervisor: timeout/);
  assert.match(text, /not an investment conclusion/);
  assert.match(researchErrorMessage([{ stage: "financial", code: "unavailable" }]), /financial: unavailable/);
});

test("untrusted evidence is escaped, including attributes", () => {
  assert.equal(
    escape('<img src=x onerror="attack()">'),
    "&lt;img src=x onerror=&quot;attack()&quot;&gt;",
  );
  assert.ok(!json({ text: "<script>attack()</script>" }).includes("<script>"));
  assert.ok(!status("<img>").includes("<img>"));
});
test("empty charts do not fabricate data or market values", () => {
  assert.match(lineChart([]), /Capture a snapshot/);
  assert.match(candleChart([]), /No price history/);
  const svg = candleChart([
    {
      open: "40",
      close: "41",
      high: "42",
      low: "39",
      timestamp: "2025-01-01T00:00:00Z",
    },
  ]);
  assert.match(svg, /C 41/);
  assert.match(svg, /<rect/);
});
test("HTTP credentials stay in headers and cache/cookie/redirect use is disabled", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async (url, options) => {
      assert.equal(url, "/research");
      assert.equal(options.headers.Authorization, "Bearer ephemeral-test");
      assert.equal(options.headers["Idempotency-Key"], "request-1");
      assert.equal(options.credentials, "omit");
      assert.equal(options.cache, "no-store");
      assert.equal(options.redirect, "error");
      return new Response(JSON.stringify({ id: "run" }));
    };
    setToken("  ephemeral-test\r\n");
    assert.deepEqual(
      await request("/research", {
        method: "POST",
        body: { query: "test" },
        key: "request-1",
      }),
      { id: "run" },
    );
  } finally {
    setToken("");
    globalThis.fetch = original;
  }
});
test("errors never echo the response body", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () =>
      new Response("sensitive server detail", {
        status: 403,
        headers: { "X-Request-ID": "safe-id" },
      });
    await assert.rejects(
      request("/portfolio"),
      (error) =>
        error.status === 403 &&
        error.message.includes("safe-id") &&
        !error.message.includes("sensitive"),
    );
  } finally {
    globalThis.fetch = original;
  }
});

test("newly created records remain selected beyond the first history page", () => {
  const page = Array.from({ length: 20 }, (_, i) => ({ id: String(i) }));
  const selected = { id: "new-proposal" };
  assert.equal(withSelected(page, selected).at(-1), selected);
  assert.equal(page.length, 20);
  assert.equal(withSelected(page, page[0]).length, 20);
});

test("unauthorized login explains current server token without exposing response", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response("private-provider-detail", {
      status: 401, headers: { "X-Request-ID": "login-reference" },
    });
    await assert.rejects(request("/me"), (error) =>
      error.status === 401 &&
      error.message.includes("currently running API server") &&
      error.message.includes("login-reference") &&
      !error.message.includes("private-provider-detail"));
  } finally {
    globalThis.fetch = original;
  }
});

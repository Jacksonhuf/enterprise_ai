import { test } from "node:test";
import assert from "node:assert/strict";
import {
  api,
  APIError,
  getEvidenceGraph,
  hostAuthRecoveryAction,
  hostAuthRequest,
  sendTurn,
} from "./api";
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: { getItem: () => "demo-user" },
});

test("SSE handles every UTF-8 byte and CRLF frame boundary", async (t) => {
  const text =
    'event: answer\r\ndata: {"content":"原始缺口276.6"}\r\n\r\nevent: done\r\ndata: {"done":true}\r\n\r\n';
  const bytes = new TextEncoder().encode(text);
  const frames: any[] = [];
  t.mock.method(globalThis, "fetch", async (_url: any, init: any) => {
    assert.equal(init.headers.Authorization, "Bearer demo-user");
    assert.deepEqual(JSON.parse(init.body), { query: "业务问题" });
    return new Response(
      new ReadableStream({
        start(c) {
          for (const b of bytes) c.enqueue(Uint8Array.of(b));
          c.close();
        },
      }),
    );
  });
  await sendTurn("session/one", "业务问题", (event, data) =>
    frames.push({ event, data }),
  );
  assert.deepEqual(frames, [
    { event: "answer", data: { content: "原始缺口276.6" } },
    { event: "done", data: { done: true } },
  ]);
});
test("Authorization errors retain their status and contract code", async (t) => {
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(
        JSON.stringify({
          error: { code: "AUTHORIZATION_DENIED", message: "无权访问" },
        }),
        { status: 403 },
      ),
  );
  await assert.rejects(
    () => api("/api/v1/cognitive/models"),
    (e: any) =>
      e instanceof APIError &&
      e.status === 403 &&
      e.code === "AUTHORIZATION_DENIED",
  );
  await assert.rejects(
    () => sendTurn("s", "query", () => {}),
    (e: any) => e instanceof APIError && e.status === 403,
  );
});

test("Evidence graph uses the trusted BFF route with encoded execution identity", async (t) => {
  let requested = "";
  t.mock.method(globalThis, "fetch", async (url: any) => {
    requested = String(url);
    return new Response(
      JSON.stringify({
        contract_revision: "de.evidence-graph.v1",
        execution_id: "execution/one",
        evidence_refs: [{ evidence_id: "evd-1" }],
        graph: { nodes: [], edges: [] },
        read_only: true,
      }),
    );
  });
  const result = await getEvidenceGraph("execution/one", "session two", "message#3");
  assert.equal(
    requested,
    "/api/v1/cognitive/evidence/execution%2Fone/graph?session_id=session+two&message_id=message%233",
  );
  assert.equal(result.execution_id, "execution/one");
  assert.equal(result.evidence_refs[0].evidence_id, "evd-1");
});
test("Malformed SSE is rejected and the underlying stream is canceled", async (t) => {
  let canceled = false;
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(
        new ReadableStream({
          start(c) {
            c.enqueue(
              new TextEncoder().encode("event: answer\ndata: invalid-json\n\n"),
            );
          },
          cancel() {
            canceled = true;
          },
        }),
      ),
  );
  await assert.rejects(() => sendTurn("s", "query", () => {}), SyntaxError);
  assert.equal(canceled, true);
});

test("Request tracing preserves safe IDs and rejects unsafe response identifiers", async (t) => {
  const { formatAPIError } = await import("./api");
  let index = 0;
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(
        JSON.stringify({
          request_id:
            index++ === 0 ? "request_trace123" : "untrusted/id?value=secret",
          error: { code: "CAPABILITY_UNAVAILABLE", message: "服务不可用" },
        }),
        { status: 503 },
      ),
  );
  let first: any;
  try {
    await api("/failure");
  } catch (e) {
    first = e;
  }
  assert.equal(first.requestId, "request_trace123");
  assert.match(formatAPIError(first), /request_trace123/);
  let second: any;
  try {
    await api("/failure");
  } catch (e) {
    second = e;
  }
  assert.equal(second.requestId, undefined);
  assert.equal(formatAPIError(second), "服务不可用");
});

test("Host registration distinguishes duplicate email and switches back to login", async (t) => {
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(
        JSON.stringify({
          success: false,
          error: { code: 1000, message: "user with this email already exists" },
        }),
        { status: 400 },
      ),
  );
  let failure: any;
  try {
    await hostAuthRequest("register", {
      email: "existing@example.com",
      username: "Existing",
      password: "not-a-secret",
    });
  } catch (error) {
    failure = error;
  }
  assert.equal(failure instanceof APIError, true);
  assert.equal(failure.status, 400);
  assert.equal(failure.code, "ACCOUNT_EMAIL_EXISTS");
  assert.match(failure.message, /已注册/);
  assert.equal(hostAuthRecoveryAction(failure), "login");
});

test("Host registration reports duplicate usernames without leaving registration", async (t) => {
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(
        JSON.stringify({
          success: false,
          error: { code: 1000, message: "user with this username already exists" },
        }),
        { status: 400 },
      ),
  );
  let failure: any;
  try {
    await hostAuthRequest("register", {});
  } catch (error) {
    failure = error;
  }
  assert.equal(failure.code, "ACCOUNT_USERNAME_EXISTS");
  assert.equal(hostAuthRecoveryAction(failure), "");
});

test("Host login and upstream failures use actionable non-secret messages", async (t) => {
  let status = 401;
  t.mock.method(
    globalThis,
    "fetch",
    async () =>
      new Response(
        JSON.stringify({
          success: false,
          error: {
            code: 1001,
            message: status === 401 ? "Login failed" : "database password leaked",
          },
          request_id: status === 503 ? "request_retry123" : undefined,
        }),
        { status },
      ),
  );
  await assert.rejects(
    () => hostAuthRequest("login", {}),
    (error: any) =>
      error instanceof APIError &&
      error.code === "INVALID_CREDENTIALS" &&
      error.message === "邮箱或密码不正确。",
  );
  status = 503;
  await assert.rejects(
    () => hostAuthRequest("login", {}),
    (error: any) =>
      error instanceof APIError &&
      error.code === "HOST_AUTH_UNAVAILABLE" &&
      error.requestId === "request_retry123" &&
      !error.message.includes("password"),
  );
});

test("Malformed host error messages still produce a safe API error", async (t) => {
  t.mock.method(globalThis, "fetch", async () =>
    new Response(JSON.stringify({ error: { message: ["unexpected shape"] } }), { status: 503 }),
  );
  await assert.rejects(
    () => hostAuthRequest("login", {}),
    (error: unknown) => error instanceof APIError && error.code === "HOST_AUTH_UNAVAILABLE",
  );
});

test("isFailClosedStatus matches only 401/403/404 APIError instances", async () => {
  const { isFailClosedStatus } = await import("./api");
  for (const status of [401, 403, 404]) {
    assert.equal(
      isFailClosedStatus(new APIError(status, "AUTHORIZATION_DENIED", "denied")),
      true,
    );
  }
  for (const status of [400, 409, 429, 500, 502, 503]) {
    assert.equal(
      isFailClosedStatus(new APIError(status, "UNAVAILABLE", "transient")),
      false,
    );
  }
  assert.equal(isFailClosedStatus(new Error("network")), false);
  assert.equal(isFailClosedStatus(null), false);
});

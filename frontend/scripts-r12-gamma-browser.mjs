#!/usr/bin/env node
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { accessSync, constants } from "node:fs";
import { mkdtemp, mkdir, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";
import { preview } from "vite";

function resolveChromium() {
  const candidates = [
    process.env.CHROMIUM_EXECUTABLE_PATH,
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/google-chrome",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  ].filter(Boolean);
  for (const path of candidates) {
    try {
      accessSync(path, constants.X_OK);
      return path;
    } catch {}
  }
  throw new Error("No Chromium executable found; set CHROMIUM_EXECUTABLE_PATH");
}

function readJSON(req) {
  return new Promise((resolve, reject) => {
    let raw = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => (raw += chunk));
    req.on("end", () => {
      try {
        resolve(JSON.parse(raw || "{}"));
      } catch (error) {
        reject(error);
      }
    });
    req.on("error", reject);
  });
}

function sendJSON(res, status, body) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

function fixture(status, quantity, executionID) {
  const serviceRef = { service_id: "replenishment-gap", version: "v1.1" };
  const step = { step_id: "gap", execution_id: executionID, status };
  if (status === "EMPTY") {
    return {
      service_execution_id: `svc-empty-${quantity}`,
      status,
      service_ref: serviceRef,
      dependency_snapshot_ref: `snapshot-empty-${quantity}`,
      result: null,
      step_executions: [step],
      error: null,
    };
  }
  return {
    service_execution_id: `svc-partial-${quantity}`,
    status,
    service_ref: serviceRef,
    dependency_snapshot_ref: `snapshot-partial-${quantity}`,
    result: {
      summary: "已返回部分物料",
      type: "TABLE",
      columns: [
        { name: "物料", data_type: "STRING" },
        { name: "原始缺口", data_type: "DECIMAL" },
      ],
      rows: [["芯片", "276.6"]],
    },
    step_executions: [step],
    partial_reason: "第二步计算超时",
    error: {
      code: "EXECUTION_TIMEOUT",
      message: "第二步计算超时",
      retryable: true,
    },
  };
}

const temp = await mkdtemp(join(tmpdir(), "cognara-r12-gamma-"));
const de = createServer(async (req, res) => {
  if (req.method !== "POST" || req.url !== "/internal/v1/service-executions") {
    sendJSON(res, 404, {
      request_id: "r12-gamma-route",
      error: { code: "ASSET_UNAVAILABLE", message: "fixture route missing", retryable: false },
    });
    return;
  }
  try {
    const body = await readJSON(req);
    const quantity = Number(body.arguments?.target_quantity);
    if (quantity === 5) {
      sendJSON(res, 200, fixture("EMPTY", quantity, "exec-r12-empty"));
    } else if (quantity === 6) {
      sendJSON(res, 200, fixture("PARTIAL", quantity, "exec-r12-partial"));
    } else if (quantity === 7) {
      sendJSON(res, 403, {
        request_id: "r12-gamma-403",
        error: { code: "AUTHORIZATION_DENIED", message: "执行授权已撤销", retryable: false },
      });
    } else if (quantity === 8) {
      sendJSON(res, 503, {
        request_id: "r12-gamma-503",
        error: { code: "CAPABILITY_UNAVAILABLE", message: "依赖服务暂时不可用", retryable: true },
      });
    } else if (quantity === 9) {
      sendJSON(res, 504, {
        request_id: "r12-gamma-504",
        error: { code: "EXECUTION_TIMEOUT", message: "执行超时", retryable: true },
      });
    } else if (quantity === 10) {
      await new Promise((resolve) => {
        const timer = setTimeout(resolve, 5000);
        req.once("close", () => {
          clearTimeout(timer);
          resolve();
        });
      });
      if (!res.destroyed) {
        sendJSON(res, 200, fixture("EMPTY", quantity, "exec-r12-stop"));
      }
    } else {
      sendJSON(res, 400, {
        request_id: "r12-gamma-invalid",
        error: { code: "INVALID_REQUEST", message: "fixture quantity missing", retryable: false },
      });
    }
  } catch (error) {
    sendJSON(res, 400, {
      request_id: "r12-gamma-json",
      error: { code: "INVALID_REQUEST", message: String(error), retryable: false },
    });
  }
});
await new Promise((resolve) => de.listen(18035, "127.0.0.1", resolve));

const a4 = createServer((req, res) => {
  if (req.method !== "GET") {
    return sendJSON(res, 405, { error: { code: "METHOD_NOT_ALLOWED" } });
  }
  const requestURL = new URL(req.url || "/", "http://127.0.0.1:18082");
  const prefix = "/api/a4/assets/";
  const suffix = "/context";
  if (
    !requestURL.pathname.startsWith(prefix) ||
    !requestURL.pathname.endsWith(suffix)
  ) {
    return sendJSON(res, 404, { error: { code: "ASSET_UNAVAILABLE" } });
  }
  const assetID = decodeURIComponent(
    requestURL.pathname.slice(prefix.length, -suffix.length),
  );
  return sendJSON(res, 200, {
    level: requestURL.searchParams.get("level") || "STANDARD",
    asset: {
      asset_id: assetID,
      kind: "B2_METRIC",
      name: "r12 smoke metric",
      status: "EFFECTIVE",
      version: { package_version: "v1", activation_revision: 1 },
    },
    professional: {
      object_id: "metric-shortage-qty",
      definition: "r12 smoke fixture",
      definition_digest: "a".repeat(64),
    },
  });
});
await new Promise((resolve) =>
  a4.listen(18082, "127.0.0.1", resolve),
);

const backendArgs = [
  "--demo",
  "--port",
  "18080",
  "--data",
  join(temp, "state.json"),
  "--cognitive-url=http://127.0.0.1:18035",
];
const backend = spawn(
  process.env.COGNARA_SMOKE_BINARY || "/tmp/cognara-dev",
  backendArgs,
  {
    stdio: "ignore",
    env: {
      ...process.env,
      COGNARA_SERVICE_TOKEN:
        process.env.COGNARA_SERVICE_TOKEN || "r12-gamma-browser-token",
      ABC_BASE_URL: process.env.ABC_BASE_URL || "http://127.0.0.1:18082",
    },
  },
);
let server;
let browser;
try {
  for (let i = 0; ; i++) {
    try {
      if ((await fetch("http://127.0.0.1:18080/ready")).ok) break;
    } catch {}
    if (i === 100) throw new Error("Backend did not become ready");
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  server = await preview({
    preview: {
      port: 14174,
      strictPort: true,
      proxy: { "/api": { target: "http://127.0.0.1:18080", changeOrigin: true } },
    },
  });
  browser = await chromium.launch({
    executablePath: resolveChromium(),
    args: ["--no-sandbox"],
  });
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  await page.goto("http://127.0.0.1:14174/login");
  await page.evaluate(() =>
    localStorage.setItem("cognara_demo_identity", "demo-user"),
  );
  await page.goto("http://127.0.0.1:14174/apps");
  await page.waitForLoadState("networkidle");
  await page
    .locator(".application-card")
    .first()
    .getByRole("button", { name: /^进入应用：/ })
    .click();
  await page.waitForURL("**/chat/**");
  let textarea = page.locator(".composer textarea");
  await textarea.waitFor();
  let sessionID = new URL(page.url()).pathname.split("/chat/")[1];
  async function capture(name) {
    if (!process.env.COGNARA_R12_CAPTURE) return;
    const notice = page.locator(".message-result-alert").last();
    if (await notice.count()) {
      await notice.scrollIntoViewIfNeeded();
    } else {
      await page.locator(".chat-scroll").evaluate((element) => {
        element.scrollTop = element.scrollHeight;
      });
    }
    await page.waitForTimeout(100);
    await mkdir(process.env.COGNARA_R12_CAPTURE, { recursive: true });
    await page.screenshot({
      path: join(process.env.COGNARA_R12_CAPTURE, name),
      fullPage: true,
    });
  }

  async function send(quantity, expectedStatus) {
    const response = expectedStatus
      ? page.waitForResponse(
          (candidate) =>
            candidate.request().method() === "POST" &&
            candidate.url().includes(`/api/v1/agent-chat/${sessionID}`),
        )
      : null;
    await textarea.fill(`SO1002需求增加到${quantity}后，有多少物料缺口？`);
    await textarea.press("Enter");
    if (response) {
      assert.equal((await response).status(), expectedStatus);
    }
  }

  async function openChat() {
    await page.goto("http://127.0.0.1:14174/apps");
    await page.waitForLoadState("networkidle");
    await page
      .locator(".application-card")
      .first()
      .getByRole("button", { name: /^进入应用：/ })
      .click();
    await page.waitForURL("**/chat/**");
    textarea = page.locator(".composer textarea");
    await textarea.waitFor();
    sessionID = new URL(page.url()).pathname.split("/chat/")[1];
  }

  await send(5);
  await page
    .getByText("本次查询未返回满足条件的数据。EMPTY 表示无数据，不等同于数值 0。", {
      exact: true,
    })
    .waitFor();
  assert.equal(await page.locator(".message.assistant").count(), 1);
  assert.doesNotMatch(
    await page.locator(".message.assistant").innerText(),
    /原始缺口\s*0/,
  );
  await capture("r12-gamma-empty-1280.png");

  await send(6);
  await page
    .getByText("本次结果不完整：第二步计算超时", { exact: true })
    .waitFor();
  assert.equal(await page.locator(".message.assistant").count(), 2);
  await capture("r12-gamma-partial-1280.png");

  const snapshot = await page.evaluate(async (id) => {
    const response = await fetch(`/api/v1/messages/${id}/load?limit=200`, {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("cognara_demo_identity")}`,
      },
    });
    if (!response.ok) throw new Error(`messages ${response.status}`);
    return response.json();
  }, sessionID);
  assert.equal(snapshot.data.length, 4);
  assert.equal(snapshot.data[1].result.status, "EMPTY");
  assert.equal(snapshot.data[3].result.status, "PARTIAL");
  assert.equal(snapshot.data[3].result.partial_reason, "第二步计算超时");

  for (const [quantity, expectedStatus] of [
    [7, 403],
    [8, 503],
    [9, 504],
  ]) {
    await page.goto("http://127.0.0.1:14174/apps");
    await page.waitForLoadState("networkidle");
    await page
      .locator(".application-card")
      .first()
      .getByRole("button", { name: /^进入应用：/ })
      .click();
    await page.waitForURL("**/chat/**");
    textarea = page.locator(".composer textarea");
    await textarea.waitFor();
    sessionID = new URL(page.url()).pathname.split("/chat/")[1];
    await send(quantity, expectedStatus);
    await page
      .locator(".t-alert")
      .filter({ hasText: "认知服务未完成请求" })
      .last()
      .waitFor();
    assert.equal(
      await page.locator(".message.assistant").count(),
      0,
      `business failure ${quantity} must not persist an assistant message`,
    );
  }
  await capture("r12-gamma-error-1280.png");

  await openChat();
  await send(10);
  await page.getByRole("button", { name: "停止接收", exact: true }).waitFor();
  const stopResponse = page.waitForResponse(
    (candidate) =>
      candidate.request().method() === "POST" &&
      candidate.url().endsWith(`/api/v1/sessions/${sessionID}/stop`),
  );
  await page.getByRole("button", { name: "停止接收", exact: true }).click();
  assert.equal((await stopResponse).status(), 200);
  await page
    .locator(".chat-stop-notice")
    .getByText(
      "当前同步执行没有可用的远端取消能力；已停止本地接收，但不能声称远端已经取消。",
      { exact: false },
    )
    .waitFor();
  assert.equal(await page.locator(".message.assistant").count(), 0);
  await capture("r14-stop-not-supported-1280.png");

  const statusCases = [
    ["ACCEPTED", "远端已受理取消请求，但受理不等于已经停止。"],
    ["CANCELED", "远端报告执行已取消。"],
    ["ALREADY_TERMINAL", "远端执行已经结束，本次取消没有重新执行业务。"],
    ["UNREACHABLE", "无法连接远端确认取消状态。"],
    ["UNKNOWN", "远端执行状态未知，可能仍在运行。"],
  ];
  for (const [status, expected] of statusCases) {
    await openChat();
    await send(10);
    await page.getByRole("button", { name: "停止接收", exact: true }).waitFor();
    await page.route(
      `**/api/v1/sessions/${sessionID}/stop`,
      async (route) => {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            success: true,
            remote_cancel_status: status,
            recovery_required: true,
            turn_id: `turn-${status.toLowerCase()}`,
          }),
        });
      },
    );
    const stopResponse = page.waitForResponse(
      (candidate) =>
        candidate.request().method() === "POST" &&
        candidate.url().endsWith(`/api/v1/sessions/${sessionID}/stop`),
    );
    await page.getByRole("button", { name: "停止接收", exact: true }).click();
    assert.equal((await stopResponse).status(), 200);
    const notice = page.locator(".chat-stop-notice");
    await notice.getByText(expected, { exact: false }).waitFor();
    await notice
      .getByText("后端保留了恢复凭据", { exact: false })
      .waitFor();
    assert.equal(
      await page.locator(".message.assistant").count(),
      0,
      `${status} must stop local receipt without creating an assistant message`,
    );
    await page.unroute(`**/api/v1/sessions/${sessionID}/stop`);
  }
  console.log(
    "PASS R12-gamma: EMPTY/PARTIAL persisted; 403/503/504 left no assistant output; stop status/recovery matrix rendered without assistant output",
  );
} finally {
  await browser?.close();
  if (server) await new Promise((resolve) => server.httpServer.close(resolve));
  await new Promise((resolve) => a4.close(resolve));
  backend.kill("SIGTERM");
  await new Promise((resolve) =>
    backend.exitCode !== null ? resolve() : backend.once("exit", resolve),
  );
  await new Promise((resolve) => de.close(resolve));
  await rm(temp, { recursive: true, force: true });
}

// Opt-in browser smoke against the local demo stack. Creates fresh sessions.
const assert = require('node:assert/strict');
const { chromium } = require('playwright-core');

const base = 'http://127.0.0.1:5173';
const orderApp = process.argv[2];
const pilot = process.argv[3];
const appID = /^(?:app_[0-9a-f]{24}|channel-replenishment-449)$/;

async function ask(page, app, title, query) {
  await page.goto(base + '/login');
  const session = await page.evaluate(async ({ app, title }) => {
    const response = await fetch(`/api/v1/cognitive/apps/${app}/sessions`, {
      method: 'POST',
      headers: { Authorization: 'Bearer demo-user', 'Content-Type': 'application/json' },
      body: JSON.stringify({ title }),
    });
    if (!response.ok) throw new Error(`Session creation returned ${response.status}`);
    return (await response.json()).session_id;
  }, { app, title });
  await page.goto(`${base}/apps/${app}/chat/${session}`);
  await page.locator('.composer textarea').fill(query);
  const pending = page.waitForResponse(response => response.url().includes('/agent-chat/'), { timeout: 175_000 });
  await page.locator('.composer button').filter({ hasText: /发送/ }).click();
  const response = await pending;
  assert(response.ok(), `Chat returned ${response.status()} in ${session}: ${await response.text()}`);
  const lines = (await response.body()).toString('utf8');
  const event = lines.match(/^event: answer\r?\ndata: (.+)$/m);
  assert(event, `No answer event in ${session}`);
  const message = JSON.parse(event[1]);
  const shown = await page.locator('.message.assistant .message-content').first().innerText();
  assert.equal(message.result?.status, 'SUCCESS', `No successful tool result in ${session}: ${shown}`);
  assert(message.execution_id, `No execution reference in ${session}`);
  console.log(JSON.stringify({ title, app, session, message: message.id, executions: message.execution_ids, shown }));
  return { message, shown };
}

async function main() {
  assert(appID.test(orderApp) && appID.test(pilot), 'Usage: node scripts-check-local-order-chat.cjs <order-app-id> <cross-business-app-id>');
  const browser = await chromium.launch({ channel: 'msedge' });
  try {
    const page = await browser.newPage();
    await page.addInitScript(() => localStorage.setItem('cognara_demo_identity', 'demo-user'));
    for (const app of [orderApp, pilot]) {
      const { shown } = await ask(page, app, 'SO1002 客户与下单时间', '请查询 SO1002 的客户名称和下单时间，不是需求交期。');
      assert.match(shown, /华南渠道客户/);
      assert.match(shown, /2026[-年]0?4[-月]0?1/);
    }
    const item = await ask(page, orderApp, '订单商品', '请查询 SO1002 订购的商品编号、商品名称和原订单数量。');
    assert.match(item.shown, /FG_A100/);
    assert.match(item.shown, /智能网关/);
    assert.match(item.shown, /200/);
    const shipment = await ask(page, pilot, '补货测算', 'SO1002需求增加到350后，有多少物料缺口？');
    assert.equal(shipment.message.result.result?.rows?.length, 4);
    const graph = await ask(page, pilot, '替代料图查询', '请查询 BL-02 对应的替代物料。');
    assert.equal(graph.message.result.result?.c1_graph?.edges?.length, 2);
    assert.match(graph.shown, /ALT-01/);
    assert.match(graph.shown, /ALT-02/);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });

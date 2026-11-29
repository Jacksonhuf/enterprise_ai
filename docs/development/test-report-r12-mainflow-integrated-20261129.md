# R12 主流程真实 D/E 与证据验收（2026-11-29）

## 范围

本轮优先闭环用户主流程，不扩展治理或运维页面：

**应用读取 → 发布检查 → 创建会话 → SO1002 聊天 → D/E 执行 → 业务结果 →
EvidenceResponse → 用量事件 → outbox 清零**

浏览器身份仍使用显式 demo 身份；D/E 执行为真实 `fg_api`，不是 `mockae`。
这不代表生产 SSO 或真实 A/B/C 已完成。

## 实现

- `fg_de_smoke.py` 的 integrated SO1002 链新增消息读取、证据 GET 和冻结
  `EvidenceResponse` Schema 校验。
- 主流程烟测要求执行 ID 一致、业务状态为 `SUCCESS`，且实际依赖非空。
- `scripts-smoke.mjs` 支持 `COGNARA_SMOKE_COGNITIVE_URL`，使 Chromium 回归可把
  F/G 指向真实 `fg_api`，不再固定使用 `mockae`。
- 聊天证据抽屉增加统一的“计算依据”区，兼容：
  - mock/验证服务的 `formula`；
  - integrated D/E 的 `steps`、`rules_applied`、`result_digest`；
  - 没有可展示计算字段时的明确空态。

## 实际验证

### API 双进程

命令环境：

- F/G：本机 Go `cognara-dev`，`--cognitive-url=http://127.0.0.1:18135`
- D/E：`uvicorn app.fg_api:app`
- `DE_FG_DOWNSTREAM=integrated`
- `FG_DE_SMOKE_INTEGRATED=1`
- `FG_DE_SMOKE_CHAIN=1`

结果：

```text
F/G health: UP
D/E health: UP, mock=False, downstream_data=INTEGRATED
unsigned assets/discover: 401
asset selector + context: OK
integrated SO1002 chain: OK
EvidenceResponse Schema: PASS
usage recorded: PASS
D/E outbox_total=0, outbox_pending=0, outbox_exhausted=0
```

### Chromium + 真实 D/E

F/G 以 `--cognitive-url` 指向真实 D/E，浏览器完整回归通过：

- 登录并进入已授权应用；
- 发送 SO1002 请求并显示 `276.6`；
- 打开“依据与来源”；
- 显示实际依赖、来源引用和计算依据；
- 其余应用、发布、治理、设置和 41 个 R18 抽页回归继续通过。

## 验证门禁

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 150 tests，0 failed |
| Cognara TypeScript | 通过 |
| Vite production build | 通过，3456 modules |
| 真实 D/E API integrated smoke | 通过 |
| Chromium + 真实 D/E | 通过 |
| EvidenceResponse `jsonschema` | 通过 |

## 状态结论

R12 主流程的 D/E 业务适配、结果与证据展示已经形成可重复验收证据。R12 保持开发中，
因为生产 SSO/G1、真实 A/B/C 与商业模型、退役/超时完整矩阵和联合 UAT 仍开放。

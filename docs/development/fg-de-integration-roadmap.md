# F/G ↔ D/E 真实联调开发路线图

版本 1.0 · 2026-11-23 · 在 `ontoexec/app.fg_api` 可提供生产式内部路由后，重写 S2 优先级与可执行 PR 队列。

## 1. 前提变化（相对 v1.2 台账）

| 项目 | 原假设 | 当前可执行事实 |
|---|---|---|
| A–E 业务适配 | 默认 `mockae` 本机夹具；真实提供方「待外部联调」 | D/E 以 `fg_api` 暴露 FGX 内部路由，回调 F/G `identity` / `authorization` |
| 开发入口 | `make dev-api` 隐式起 Mock 8081 | `--cognitive-url http://127.0.0.1:8033` + 共享 `COGNARA_SERVICE_TOKEN`，**不**起 mockae |
| R12 阻塞 | 「A–E 可用端点」未就绪 | **不再以 Mock 替代验收**；以 D/E 为默认联调目标，mockae 仅作契约回归对照 |
| R11 阻塞 | 「需联合确认」才能开发 | 以 `contracts/api/fg-ae-v0.3.json` + 现有 HTTP 捕获为基线，与 D/E 逐路由对齐，差异登记版本化 |
| 身份 R09/R10 | 与 R12 强绑定 | 浏览器仍用 demo 身份即可打通 **R12-α**（委托链 + 403 门禁）；生产 SSO 仍单独验收 |

**口径**：demo 身份 + 真实 D/E = 「真实业务适配联调」；demo 身份 ≠ 生产身份验收（R09/R10 不变）。

## 2. 台账状态调整（R02 / R11 / R12 / R19 / R22）

| ID | 新状态 | 说明 |
|---|---|---|
| R11 | **兼容面已冻结，待联合签认** | 18个正式操作和3个异步任务扩展已进入版本化运行 freeze；16条D/E路由、5条Go侧操作、请求/响应Schema、错误信封、请求ID、幂等与证据均受机器门禁保护。正式`ExecutionRequest`兼容Profile仍为OPEN |
| R12 | **开发中** | 本地双进程可验；CI 跑 `fg_de_smoke` + D/E 单测；全链 HTTP 验收见下文子任务 |
| R02 | 矩阵列 **Mock→D/E** | PAGE-001/002、F2 配置、证据链标记为「D/E 真实（demo 身份）」 |
| R19 | **开发中** | SO1002 夹具在 D/E `rules` 模式与 mockae 对齐；扩展夹具跟 R12-γ |
| R22 | 联合环境挂钩 **CONNECTED（真实 D/E）** | 彩排台账从 mock shape 升级为「F/G + fg_api」实连记录 |

mockae：**保留**，用途改为 (1) 无 Python 环境的纯 Go CI 子集；(2) 契约回归 golden；(3) 故障注入对照。不再作为「默认 A–E」。

## 3. 推荐本地拓扑

```text
终端 A: make dev-de          # uvicorn fg_api :8033
终端 B: make dev-api-de      # cognara-dev --cognitive-url → :8033
终端 C: make dev-ui          # :5173
```

环境（两端一致）：

- `COGNARA_SERVICE_TOKEN`：随机 hex，两端相同
- `DE_FG_URL=http://127.0.0.1:8080`（D/E 回调 F/G）
- `DE_FG_DOWNSTREAM=rules`（默认，SO1002 三条纯规则）或 `integrated`（D 五类 + 可选 C2/G1 HTTP）

一键烟测：`make fg-de-smoke`（起双进程、健康检查、未签名请求拒止）。

详情见 [ontoexec/FG_INTEGRATION.md](../../ontoexec/FG_INTEGRATION.md)。

## 4. S2 重排：先 D/E 真链，再并行 S1 生产 apply

| 顺序 | 代号 | 交付物 | 验收 | 估日 |
|:---:|---|---|---|---:|
| 1 | **R12-α** | Makefile/CI 默认 D/E 烟测；README 去 Mock 默认表述 | CI 绿；未配置 token 时明确失败 | ✅ |
| 2 | **R12-β** | Go HTTP：发布检查 → 会话 → `cognitive_call_service`（SO1002）→ 证据 GET，对真实 `fg_api` | `TestFGDESO1002ReleaseChatEvidenceChain`（`COGNARA_REQUIRE_FG_DE_TESTS=1`） | ✅ |
| 3 | **R11-β** | `validate-fg-de-contract-coverage` + ledger；`Client.Do` capture | SO1002 链 5 类路径 + 豁免表 | ✅ |
| 4 | **R12-γ** | 403/撤权/退役/超时/`VERSION_INCOMPATIBLE` 矩阵（D/E + F/G 双侧） | 撤权/外租户/非法数量/不可达；客户端超时 ✅ | 大部分 ✅ |
| 5 | **R12-δ** | `services/discover`、模型 `cognitive_call_service`、`/executions` 规则 | `TestFGDE*` v1.85 | ✅ |
| 6 | **R19-β** | 无缺口/无权限/退役版本夹具在 D/E 可重复 | 无缺口 qty≤20、`input_schema` 拒非法订单 | 部分 ✅ |
| 7 | **R02-β** | 17 条目 matrix JSON：`provider: de-fg-api` / `identity: demo` | v1.84 fixture + CI | ✅ |

**不阻塞**：R05–R08 生产 MySQL apply、R09 生产 SSO。S2 与 S1 可并行，但 **R12-β 完成前不登记 R12 已验收**。

## 5. FGX 操作 ↔ 本轮 D/E 实现

| FGX | 路径 | D/E（fg_api） | F/G 调用点 | 下一 PR |
|:---:|---|:---:|:---:|---|
| 01 | assets/discover | ✓ | 选择器、runtime tools | capture + R02 |
| 02 | assets/context | ✓ | 发布检查、runtime | R12-β |
| 03 | references/validate | ✓ | 发布检查 | R12-β |
| 04 | services/discover | ✓ | 配置 E 引用 | R12-δ |
| 05 | executions | ✓ | `cognitive_execute` | R12-β |
| 06 | service-executions | ✓ | `cognitive_call_service` | R12-δ |
| 07 | executions/…/evidence | ✓ | 证据面板 | R12-β |
| 08–18 | 事件/状态/取消等 | 部分 | D/E 已发 audit/usage（outbox 重试）；其余 | R13/R14，不冒充 R12 完成 |

## 6. 阶段门修订（仅 S2 行）

| 阶段 | 任务 | 原退出条件 | **修订退出条件** |
|---|---|---|---|
| S2 可信接入 | R09–R12、R16 | 真实身份、模型、A–E 至少一条 E2E | **R12-β + R12-γ 在 D/E 下通过**；R09/R10/R16 仍可 demo/夹具；模型非商业实测 |

S5 联合 UAT（R22）仍要求 R10 + 生产身份；S2 只证明 **业务适配与权限回调** 非 Mock。

## 7. 仍明确 Mock / 未连接的能力

- 浏览器用户目录、组、角色（R10）
- 商业模型凭据与质量（R16）
- C2/G1 真 HTTP（仅 `DE_FG_DOWNSTREAM=integrated` 且配置 URL 时）
- 事件 outbox 与远端取消（R13/R14）
- 多实例生产与联合环境 SSO（R20/R22 生产门）

## 8. 相关文件

- 任务主台账：[remaining-work-and-delivery-plan.md](./remaining-work-and-delivery-plan.md)（v1.82 增量）
- 契约说明：[fg-ae-contracts.md](./fg-ae-contracts.md)
- D/E 运行：[FG_INTEGRATION.md](../../ontoexec/FG_INTEGRATION.md)
- 烟测脚本：[fg_de_smoke.py](../../ontoexec/scripts/fg_de_smoke.py)

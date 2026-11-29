# R12-γ 主流程失败关闭与终态语义专项（2026-11-29）

## 目标

主流程成功结果已经通过真实 F/G + D/E 验收。本轮补齐失败和边界结果，确保以下情况
不会被误报为完整成功，也不会留下业务或事件副作用：

- 撤权后的继续执行和证据读取；
- 跨企业证据访问；
- D/E 不可达；
- D/E 响应超时；
- 不兼容服务版本；
- 非法订单和数量；
- `EMPTY` 无数据；
- `PARTIAL` 部分完成及真实原因。

## 实现

### F/G 业务终态投影

新增 `projectChatServiceResult`：

- `SUCCESS`：必须提供非空 summary，正常生成业务结论；
- `EMPTY`：生成“未返回满足条件的数据”，不使用数值 0；
- `PARTIAL`：保留可用 summary，并明确显示 `partial_reason`；
- `FAILED`、未知状态、空 PARTIAL 原因或畸形响应：拒绝生成确定结论。

因此 D/E 的 `EMPTY/PARTIAL` 不再被 F/G 统一误报为 503。

### 前端结果状态

聊天消息按业务状态显示：

- EMPTY：信息提示，明确“无数据不等于 0”；
- PARTIAL：警告提示和提供方给出的不完整原因；
- FAILED：错误提示，不展示为成功结果；
- SUCCESS：保持原结果卡片。

### 浏览器故障矩阵

新增 `frontend/scripts-r12-gamma-browser.mjs`，启动真实 Go F/G 和一个确定性的 D/E
契约测试服务。测试服务按目标数量返回不同结果，生产代码中不增加故障开关：

- 目标数量 5：EMPTY；
- 目标数量 6：PARTIAL，带真实部分结果和原因；
- 目标数量 7：403；
- 目标数量 8：503；
- 目标数量 9：504。

截图证据：

- [EMPTY 无数据](artifacts/r12-gamma-empty-1280.png)
- [PARTIAL 部分结果](artifacts/r12-gamma-partial-1280.png)
- [403/503/504 失败态](artifacts/r12-gamma-error-1280.png)

### 副作用失败关闭

R12 双进程测试增强为：

- 撤权后的聊天和证据读取不新增 usage；
- 撤权后的拒绝不新增 outbox；
- D/E 不可达不提交消息、不新增 usage/outbox；
- D/E 超时不提交消息、不新增 usage/outbox。

## 验证

| 检查 | 结果 |
|---|---|
| Go `projectChatServiceResult` 纯函数测试 | 通过：SUCCESS/EMPTY/PARTIAL/FAILED/畸形状态 |
| Go 聊天集成测试 `TestFGChatProjectsEmptyAndPartialServiceResults` | 已新增；验证 EMPTY/PARTIAL 持久化、SSE 文案和 usage，待 Linux CI 执行 |
| `npm run test:r12-gamma-browser` | 通过：EMPTY/PARTIAL 持久化；403/503/504 无 assistant 消息 |
| 前端业务状态投影测试 | 通过：EMPTY/PARTIAL/FAILED/SUCCESS |
| `npm run test:cognara` | 151 tests，0 failed |
| Cognara TypeScript | 通过 |
| Vite production build | 通过，3457 modules |
| D/E 契约测试 | EMPTY/PARTIAL/FAILED 状态及原因已有冻结 Schema 测试 |
| `git diff --check` | 通过 |

## 状态

- R12-γ 的 F/G 业务终态语义、浏览器故障矩阵和主要失败零副作用已补齐。
- R12 仍保持开发中：生产 SSO/G1、真实 A/B/C/商业模型、退役版本完整矩阵和联合 UAT
  仍是独立关项。
- R11 仍保持开发中：PARTIAL/EMPTY 的展示语义已补齐，但正式 ExecutionRequest 差异
  和 capture 扩展仍需联合冻结。

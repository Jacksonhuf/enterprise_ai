# ISSUE-009 · D1 入口三处不一致：空信封 500、能力码值、契约样例不可运行

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（D1 校验、错误契约、样例维护） |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-11-29 |
| 类型 | 缺陷 / 契约一致性 |
| 严重度 | 中高 |

## 1. 空信封直接 500，返回非 JSON

```http
POST /d/v1/tasks
{"task_id":"x","target":{},"payload":{}}
```

返回：**`500 Internal Server Error`**，响应体不是 JSON。

不传 `task_id` 也一样：

```http
{"target":{},"payload":{}}
→ 500 Internal Server Error
```

**期望**：`400` + `INVALID_REQUEST`，`detail` 指明缺 `capability_type`（D1-01 用例的判据）。
**现状**：未捕获异常 → 500，且破坏了"所有响应都是 Task Result JSON"的约定。

## 2. 未知能力返回 INVALID_REQUEST，而不是 CAPABILITY_UNAVAILABLE

```http
{"capability_type":"VIDEO_ANALYSIS", ...}
```

返回：

```json
{"status":"FAILED","error":{"code":"INVALID_REQUEST",
 "message":"契约校验失败 @ capability_type: 'VIDEO_ANALYSIS' is not one of [...]"}}
```

两个问题：

| 问题 | 说明 |
|---|---|
| 码值不符设计 | 设计里"能力不支持"是 `CAPABILITY_UNAVAILABLE`；现在被信封 schema 先拦成 `INVALID_REQUEST` |
| 无 `detail` 结构化字段 | 只有一段中文 message，调用方无法程序化取出 `field` / `allowed` |

**期望**：要么明确"信封层枚举即 INVALID_REQUEST，能力层用 CAPABILITY_UNAVAILABLE"的边界并写进契约，要么统一成一个码；同时补 `detail.field` 与 `detail.allowed`。

## 3. 仓库自带的契约样例在默认环境跑不通

`contracts/examples/task_envelope.order_query.json` 原样提交：

```http
POST /d/v1/tasks   （内容取自该样例）
```

返回：

```json
{"status":"FAILED","error":{"code":"AUTHORIZATION_DENIED",
 "message":"角色 ['planner'] 不在允许集合 []"}}
```

原因：样例里的 `principal_context.roles = ["planner"]`，而默认 Mock G1 的允许集合为空。

**影响**：新接入方按样例跑第一次就失败，会怀疑是环境问题而不是角色问题。契约样例应当**开箱可运行**。

**建议**：样例改用默认可用角色（如 `manager`），或在 README/样例里注明"需先在 G1 配置 planner 角色"。

## 4. 幂等不校验请求内容

```http
# 第一次
POST /d/v1/tasks  {"task_id":"idem_123","payload":{"inputs":{"qty":120,...}}}
# 第二次（同 task_id，inputs 改成 999）
POST /d/v1/tasks  {"task_id":"idem_123","payload":{"inputs":{"qty":999,...}}}
```

第二次返回 **SUCCESS**，没有报冲突。

按契约（`errors.md` 的 `IDEMPOTENCY_CONFLICT`）与 ISSUE-004 的诉求：**同键不同内容必须 409**，否则"幂等"变成"静默丢弃新请求"。

## 5. 复现命令

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8033/d/v1/tasks \
  -H 'content-type: application/json' -d '{"task_id":"x","target":{},"payload":{}}'
# → 500

curl -s -X POST http://127.0.0.1:8033/d/v1/tasks -H 'content-type: application/json' \
  -d '{"task_id":"y","capability_type":"VIDEO_ANALYSIS","target":{"asset_id":"asset:supplychain.finished_item"},"payload":{}}'
# → INVALID_REQUEST（期望 CAPABILITY_UNAVAILABLE）

curl -s -X POST http://127.0.0.1:8033/d/v1/tasks -H 'content-type: application/json' \
  -d @ontoexec/contracts/examples/task_envelope.order_query.json
# → AUTHORIZATION_DENIED（样例角色 planner 不在允许集合）
```

# #240 真实链路验收（WSL MySQL + Ontop + 受信宿主 + D/E）

2026-12-06。目标：按 #240 接入指南，把 A4 `EXECUTION_CONTEXT`、C2 查询和 D/E 执行在真实 MySQL/Ontop 上跑通。

## 环境

| 组件 | 状态 |
|---|---|
| WSL Ubuntu 24.04 | 运行中 |
| MySQL 8.0.46 | `127.0.0.1:3306`，库 `Ontology_Demo_Database` |
| Ontop 5.5.0 | `127.0.0.1:18730`，`ASK{}` 返回 true |
| A/B/C 受信宿主 | `127.0.0.1:18082`，`weknora_preprod_host:build_bindings` |
| D/E | Windows 侧，`DE_A4_MODE=abc`、`DE_C2_MODE=http`、`DE_FG_DOWNSTREAM=integrated` |

宿主配置由本机生成（不入库）：

- `WEKNORA_ENV_FILE=/opt/cognara/weknora.env`（JWT/服务令牌/签名键）
- `ABC_PREPROD_POLICY_FILE=/opt/cognara/policy.json`
- `ABC_PREPROD_APPROVAL_FILE=/opt/cognara/approval.json`
- `ABC_C2_MANIFEST_FILE=/opt/cognara/manifest.json`
- `WEKNORA_DB_PATH=/opt/cognara/weknora.db`（`auth_tokens`）

审批文件中的 `operator=abc-val-steward`、`application=a1-minimum-seed` 与 `b1_review.actors` 的 SHA-256 对齐。
Manifest 的 `dependency_revision` 取自 C2 实际依赖摘要 `9d02b872…`（不是审计事件摘要）。

## 验收结果

### 1. A4 EXECUTION_CONTEXT

```text
GET /api/a4/assets/ee2895…/context?level=EXECUTION_CONTEXT
→ 200
status = COMPATIBLE
exact_reference = {version 1.1.0, digest 333c8911…, activation_revision 1}
execution.references.config_ref = {asset ee2895…, mapping abc-val-chain, revision 2, digest 9a289b07…}
execution.references.compatibility_ref = preprod-c2-compat.9d02b872…
```

### 2. C2 真实查询

```text
POST /c2/v1/semantic-query
{"query_ir":{"config":{"key":{...},"revision":2,"digest":"9a289b07…"},"call_id":"real-call-2","query":{"object_item":"customer-order","operation":"COUNT"}}}
→ 200
{"rows":[{"count":"0"}],"row_count":1,"columns":["count"],
 "meta":{"scope_ref":"preprod-c2-scope-v1","config":{...},"duration_ms":3174,...}}
```

### 3. D/E 真实执行

```text
d.handle(RELATIONAL_SEMANTIC_QUERY, asset ee2895…)
→ 200 SUCCESS
rows = [{"count":"0"}]
evidence:
  asset.digest        = 333c8911…
  asset.mapping_id    = abc-val-chain
  config_ref          = 2
  scope_ref           = preprod-c2-scope-v1
  c2.call_id          = tsk_real_chain_5-d2-1
  c2.config_ref       = ee2895…/abc-val-chain@2
  c2.scope_ref        = preprod-c2-scope-v1
  c2.has_more         = false
```

## 本轮 D/E 改动

- D1：从 `execution.references` 读取 `config_ref` 与 `compatibility_ref`（此前只读 `execution.config_ref`，会丢引用）
- D2 HTTP：从受信资产注入 `query_ir.config`，`call_id` 做 token 安全清洗；解析 C2 `meta` 回执
- D3：`scope_ref` 优先取 C2 实际回执

## 已知边界

- 宿主 `A4 OBSERVATION_SECONDS` 默认 2s，本地 MySQL 读超过 2s 会返回 `UNAVAILABLE`；本地启动器把观察窗口调到 30s（仅联调，不改上游）
- C2 当前验证的是固定 `customer-order COUNT` 形状（B2/B3/C1 正式权威与更多查询形状仍待接入）
- `G1` 仍为 mock，`G2` 审计对账未做
- 结果 `count=0` 是 Ontop 当前数据映射结果，不是 D/E 兜底

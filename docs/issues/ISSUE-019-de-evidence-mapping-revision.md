# ISSUE-019 · D3 证据未带 A5 映射修订，mapping_version 与 mapping_id 相同

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-16 |
| 类型 | 契约缺口 |
| 严重度 | 中：结果数值与结果摘要正确，但证据不能回答“用了哪一版 A5 映射和兼容证明” |
| 状态 | 已修复并最终回归（2026-12-16 修复 `ff17981`；2026-12-17 最终 MVP 回归 `04225b2`） |

## 1. 现象

以 350 的真实服务执行为例，D3 证据
`evd_8f94b94226714acd85ae31e866a2f199` / `exe_fd82de1d59844bf5a17cddb15b9236b6`
中：

```json
{
  "mapping_id": "abc-val-replenishment",
  "mapping_version": "abc-val-replenishment",
  "config_ref": "6",
  "compatibility_proof": null,
  "scope_ref": null,
  "c2": null,
  "upstream": {"source": "GOVERNED_C2", "package": "订单、物料清单及可用库存"}
}
```

真实 MySQL 中 A5 映射 `abc-val-replenishment` 的
`a5_mapping.current_revision` 为 `2`；本次执行实际产生了 11 次 C2 查询并
使用了 C2 配置 revision `6`，但证据中没有 A5 修订 2，也没有 A4 提供的
`compatibility_proof` 或 `scope_ref`。`mapping_version` 被写成映射 ID 本身。

## 2. 复现

```bash
# 触发一次真实服务执行（或使用已有 execution_id），再读取内部证据：
# 浏览器对话 → 查看依据与来源 / BFF evidence API
# D/E 内部证据：
curl http://127.0.0.1:8034/d/v1/evidence/evd_8f94b94226714acd85ae31e866a2f199

# 对账 A5 映射修订：
mysql -N -D Ontology_Demo_Database -e \
  "select mapping_id,current_revision from a5_mapping where mapping_id='abc-val-replenishment'"
```

证据：

- `docs/development/artifacts/e2e-20261215/out/internal_evidence_350.json`
- `docs/development/artifacts/e2e-20261215/out/evidence_350.json`
- `docs/development/artifacts/e2e-20261215/out/de_SO1002_350.json`

## 3. 影响

- 业务证据的 `verification.result_digest` 能和结果核对，但对“哪一版
  A5 映射、哪一个 A4 兼容证明/范围”无法从 D3 证据追溯，正式对账只能到
  C2 配置 revision，无法到 A5 业务映射修订。
- 这与架构时序中 D3“证据字段完整性、A5 Mapping 修订、query digest 对账”
  的缺口一致；升级映射或排查结果差异时缺少可核对的证据字段。
- 如果把 `mapping_version` 当成修订号，会将映射 ID 误当成版本。

## 4. 期望

1. 按 D3 证据契约填入 A5 映射修订（本次应为 2），不要用 mapping_id 代替。
2. 原样保留 A4 执行上下文提供的 `compatibility_proof`/`scope_ref`
   （若确实没有，需在证据中明确 `null` 的原因，而非静默缺省）。
3. 在证据中保留可复核的 C2 回执引用或稳定摘要；确保能从 D3 证据追溯到
   本次 C2 查询集合与映射修订。
4. 增加“换版/映射修订变化后证据字段变化”的回归测试，并用真实服务执行验证。

## 5. 责任划分

| 方 | 责任 |
|---|---|
| D/E | D1/D2/D3 传递并写入 A5 修订、A4 兼容证明/范围、C2 回执引用 |
| A/B/C | A4 执行上下文提供准确的映射/兼容证明引用；A5 修订可读 |

## 修复记录（2026-12-16）

- 修复：C2 HTTP 执行回执 `meta` 增加来自 runtime dependencies 的
  `mapping_revision`；D/E HTTP 适配器保留该字段；D3 从 C2 回执集合提取
  唯一修订写入 `mapping_version` / `mapping_revision`，并保留 `scope_ref`
  与 C2 回执集合。A4 资产解析保留 `execution.references.compatibility_ref`，
  D1 写入 `compatibility_proof`。
- 回归：更新 D3 证据、A4 解析、D1 兼容证明与 HTTP 适配器测试；真实服务
  执行 `exe_0a05163765644cb090397c7d6f27b337` 的证据
  `evd_b43b0651983c4e7bbf1732db9ca26a12` 实测 `mapping_version="2"`、
  `mapping_revision=2`、`compatibility_proof` 为
  `preprod-c2-compat.d4a625b2338ccdabcf7ac609634d4ae4`、
  `scope_ref="preprod-c2-scope-v1"`，`c2` 含 11 条查询回执。
- 证据：`docs/development/artifacts/e2e-20261215/out/fix_verify.json`。

## 最终 MVP 端到端回归（2026-12-17）

- 最终报告：[`docs/development/test-report-mvp-e2e-20261217.html`](../development/test-report-mvp-e2e-20261217.html)；
  原始证据：`docs/development/artifacts/mvp-final-20261217/out/internal_evidence_mvpfinal.json`。
- 最终证据 `evd_f039cc75c628473c9a6f438b47a7f1d2` /
  `exe_62c972bee2ab4f888bdc3200a426c7bd` 实测：`mapping_id=abc-val-replenishment`、
  `mapping_version="2"`、`mapping_revision=2`、`config_ref="6"`、
  `compatibility_proof=preprod-c2-compat.d4a625b2338ccdabcf7ac609634d4ae4`、
  `scope_ref=preprod-c2-scope-v1`、C2 回执 11 条、`verify matches=true`。
- 状态：关闭；最终报告步骤 9 记录。

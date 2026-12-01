# INT-02 D/E 消费侧 C2 接线（Issue #240）验证报告 · 2026-12-01

## 认领范围

按 Issue `#240` 最新结论（PR `#340` 已同步 `build_abc_providers()`）：

| 角色 | 本轮交付 |
|---|---|
| A/B/C（rasuhj） | 已交付工厂与契约；本 PR **不修改** `modules/ontologymodel/` |
| D/E（本轮认领） | 同进程 `QueryProvider` 适配、`query_ir → QueryRequest` 转换、D3 `call_id/config.ref/scope_ref` 证据关联 |
| F/G / 统一宿主 | 正式身份、G1 范围与生产 MySQL/Ontop 联合验收仍待；本轮仅离线装配 |

本 PR 基于 `cursor/de-abc-integration-fixes-d21b`（#341）继续，避免与 A/B/C 源码及 Codex 总账文档冲突。

## 实现摘要

- 新增 `ontoexec/app/abc_c2.py`：
  - `set_providers(providers, evidence_factory)` / `clear_providers()` 宿主注入点；
  - 仅接受 `shape=ONE_HOP` 的 `query_ir`（拒绝 `entity_type/filters/select/sparql/sql` 等遗留形状）；
  - 读取 ACTIVE `c2_status` → 构造 `QueryRequest` → `execute_semantic_query` → 投影 rows + `abc{call_id,config_ref,scope_ref}`；
  - 将 `AuthorizationDenied` / `C2Error` 映射到 D/E `DeError`（授权拒绝 / 配置不可用 / 非法形状）。
- `ontoexec/app/resolver.py`：`DE_C2_MODE=abc`；`mode()` 暴露 `abc_providers_ready`；`reset()` 清理注入。
- `ontoexec/app/d2.py`：把 adapter 返回的 `abc` 元数据写入步骤；`has_more` 记为 `PARTIAL`。
- `ontoexec/app/d3.py`：证据 `upstream` 在存在 abc 调用时标记 `source=ABC_PROVIDERS` 并保存 `abc_calls`。
- `ontoexec/tests/test_abc_c2_consumer.py`：复用 INT-02 `OfflineScene` + `offline_only()` 护栏（禁止 dotenv/MySQL/外部 socket）。
- `make check-de` 纳入新测试与 `test_fg_resolver_config.py`。

## 验证

```text
DE_STARTUP_BOOTSTRAP=1 python3 -m pytest -q \
  ontoexec/tests/test_abc_c2_consumer.py \
  ontoexec/tests/test_fg_resolver_config.py
```

结果：全部通过（授权空集、越权 subject→`SCOPE_UNENFORCEABLE`、遗留 entity_type 拒绝、未装配 providers fail-closed、成功路径 D3 证据含 `call_id/config_ref/scope_ref`）。

另跑 `make check-de` 作为仓库门禁回归。

## 边界

- 未接真实 MySQL/Ontop、未挂统一宿主 A4 Router、未接生产 G1/G2；这些仍按 INT-02 交接说明由宿主/环境联合验收。
- 默认 `DE_C2_MODE=mock` 不变；`abc` 未注入 providers 时执行 fail-closed，不通过 Mock 绕过。
- 不关闭 Issue `#240`：本轮只完成 D/E 消费侧离线验收切片。

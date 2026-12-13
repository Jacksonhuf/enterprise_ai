# Issue #466 · 标准 F/G 运行链路纠偏

## 结论

F/G 运行时不再允许通过 `FG_CATALOG_MODE=bridge`、`DE_BRIDGE` 或
`FG_VALIDATION` 获取认知资产。资产发现、资产上下文、构建器选择器、应用发布
引用检查和 F3 资产工具只允许读取 A4；A4 未配置或不可用时失败关闭。

## 移除的非标准路径

- 删除 `FG_CATALOG_MODE`、`bridge`、`DE_BRIDGE` 和 `FG_VALIDATION` 运行时分支。
- 删除 F/G 对 D/E `/internal/v1/assets/discover`、
  `/internal/v1/assets/context` 的调用。
- 删除 D/E 资产目录、资产上下文、`context_receipt` 和 resource projection
  兼容接口及其专属测试。
- 删除正式 ExecutionRequest 的 `asset_ref`、`preconditions.context_receipt`；
  请求必须使用 `target`，并携带 `execution_options`、可信
  `principal_context`。
- 修正确定性验证分支的直接服务调用，统一发送
  `execution_options` 和 `principal_context`，不再依赖 D/E 对旧请求体的隐式补全。
- D/E 校验器改为单一 `EXECUTION_REQUEST`，与冻结契约一致地强制要求
  `correlation_context` 和 `principal_context`，并校验请求主体与签名委托一致。
- SO1002 验证服务改用 32 位正式 A4 `B2_RULE` 资产，并通过 G1 授权、
  A4 执行上下文和受控规则处理器运行；不再使用旧语义资产 ID。
- `mockae` 仅保留 D/E 执行契约替身，不再模拟 A/B/C 资产目录或上下文。

## 当前标准链路

```text
F/G Browser
  -> F3 published model runtime
  -> G1 user + application/resource authorization
  -> A4 Discover / Context Bundle / EXECUTION_CONTEXT
  -> structured BASIC_METRIC / BASIC_RULE / RELATIONAL_SEMANTIC_QUERY
  -> D1 validation and independent A4 re-check
  -> D2 professional execution
  -> D3 result + execution_id + evidence
  -> F3 explanation and turn persistence
```

## 测试证据

本地使用官方 Go 1.26 便携工具链执行：

- `go test -tags=nomsgpack -count=1 ./internal/platform/adapters/runtime`
  → PASS
- `go test -tags=nomsgpack -count=1 ./internal/platform/mockae`
  → PASS
- `go test -tags=nomsgpack -count=1 ./internal/platform/connectors/abc`
  → PASS
- `go test -tags=nomsgpack -count=1 ./internal/platform/connectors/cognitive`
  → PASS
- API 编译门禁 `-run '^$'` 覆盖 API/runtime/mockae/connectors → PASS
- API 定向验收覆盖发布模型、B2 metric、context-only、工具回执和 continuation
  → PASS；仅 Windows `CGO_ENABLED=0` 的 SQLite 子用例无法运行。

D/E Python 回归执行：

- 标准契约、freeze、FGX status、ExecutionRequest profile、A4 resolver、
  direct execution、service discovery、auth callback、health 和 route boundary
  定向套件 → PASS。
- `python -m compileall -q ontoexec/app ontoexec/tests scripts` → PASS。
- `validate-fg-contract-freeze.py` → PASS
- `validate-fg-execution-profile.py` → PASS
- `validate-fg-ae-implementation-status.py` → PASS

Windows 本地不具备 POSIX `SIGKILL`/文件锁语义，部分进程级 kill/restart 用例
不能作为本地通过证据；这些用例由 Linux CI 继续执行。

## 仍需外部验收

- 使用真实 A4、真实 D/E、ACTIVE ConfigRef、真实 IdP 和真实数据范围重跑双租户、
  撤权、预算、版本变化和故障矩阵。
- 本地 `mockae` 只证明 D/E 执行契约，不得登记为真实 A/B/C 或 B2/C2/Ontop
  数据链路通过。

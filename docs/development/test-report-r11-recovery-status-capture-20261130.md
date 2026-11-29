# R11-β 恢复、取消与运维状态契约捕获（2026-11-30）

## 目的

在 `main@fb45c46`（PR #329）上补齐 R11-β 的本地 Go→D/E 契约捕获。R14 已实现
execution lookup、两类 cancel 和 operations status，但 capture 门禁仍只覆盖早期
主链路径，台账也保留“13–18 尚未纳入”的过期说明。本轮只扩展同一文件的捕获与
门禁，不改变 API、授权、执行或取消行为。

## 实现

- `validate-fg-de-contract-coverage.py` 的 extended 门禁新增：
  - `POST /internal/v1/execution-requests/lookup`
  - `POST /internal/v1/executions/{id}/cancel`
  - `POST /internal/v1/service-executions/{id}/cancel`
  - `GET /internal/v1/operations/status`
- Go 集成测试新增共用捕获步骤：完成一次 BASIC_RULE 直接执行，以同一 canonical
  request digest 执行已受权 lookup；以 `reason=user_stop` 检查未知 execution 和
  service execution 的 cancel fail-closed 404；经 governance status 调用真实 D/E
  operations status。
- 同一 capture 文件同时在普通 D/E 和 ABC catalog 模式下校验，避免只修复单一
  catalog 路径。

## 验证

环境为 WSL Go 1.27.4、真实本地 `app.fg_api` rules 下游、demo identity 和 JSON
验证存储。固定上游依赖从仓库指定 `.tools/weknora-pinned` 恢复，未提交上游源码。

```text
COGNARA_REQUIRE_FG_DE_TESTS=1 COGNARA_REQUIRE_FG_DE_EXTENDED=1
TestFGABCModeWithLiveDE                         PASS 3.29s
TestFGDEContractCaptureCoverage                 PASS 3.21s
combined                                        PASS 7.448s
captured de-fg-api rows                         13

go test ./internal/platform/api                 PASS 34.775s
go test -race ...（上述两项捕获测试）            PASS 9.740s
```

## 边界

- 仍使用 demo identity、本地 D/E rules 和 JSON 存储，不是生产 SSO、真实 A/B/C、
  商业模型或 MySQL 联合环境；
- cancel 捕获中的未知目标验证 404 fail-closed 与响应路径，不替代真实远端强制中止；
- `ExecutionRequest` 的正式 preconditions/profile 差异仍 OPEN，本轮不单方面冻结；
- R11/R14 的生产与联合 UAT 状态不变。

# 测试报告 v1.85 · R12-δ / R12-γ 续 / R11 capture 扩展

日期：2026-11-23（UTC）

## 范围

- D/E `service_discovery_rows` + `service.discover` 判权
- Go：`TestFGDEServiceDiscoverListsReplenishmentGap`、`TestFGDEModelAgentCallServiceUsesDE`、`TestFGDEIncompatibleServiceVersionBlocksRelease`、`TestFGDEExecutionRuleDirectInvoke`
- Capture：`/internal/v1/services/discover`、`/internal/v1/executions`（ContractCapture 合并用例）

## 本地

```bash
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestFGDE ./internal/platform/api
```

## 结论

R12-δ 在 rules 模式闭环；超时/integrated 仍待 v1.86。
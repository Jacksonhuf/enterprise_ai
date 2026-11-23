# 测试报告 v1.87 · integrated 烟测 · 回调不可达 · R13 事件种子

日期：2026-11-23（UTC）

## 范围

- `DE_FG_DOWNSTREAM=integrated` 下 SO1002 全链：`TestFGDEIntegratedDownstreamSO1002Chain`
- D/E 回调不可达：`TestFGDECallbackUnreachableDeniesSignedCall`、`test_fg_callback_unreachable.py`
- R13 种子：`fg_events.py`、`TestFGDEServiceExecutionDeliversUsageToFG`、`test_fg_events.py`

## 本地

```bash
make check-de
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestFGDE ./internal/platform/api
```

## 结论

integrated 模式不再跳过 `replenishment-gap` 注册；服务成功后 F/G `Usage` 可观测。F/G 平台 outbox 同事务仍开放。
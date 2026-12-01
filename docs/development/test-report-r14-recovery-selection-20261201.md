# R14 恢复与取消选择回归（2026-12-01）

## 执行

在 Go 1.26、隔离 MySQL 8.4 DSN 下运行：

```text
go test -tags=nomsgpack -count=1 -timeout=20m \
  -run 'Test(ModelJournal|ModelContinuation|PreparedModelAnswer|Predispatch|ResumeLease)' \
  ./internal/platform/api
```

## 结果

- 共匹配 18 个顶层用例；
- 14 个本地模型、工具日志、预分派保守恢复和检查点用例及其子用例通过；
- 4 个需要真实 D/E 进程的 SIGKILL 用例按环境条件明确跳过：
  - `TestPreparedModelAnswerSIGKILLRecoveryWithRealDE`
  - `TestModelContinuationSIGKILLBeforeFinalAnswerWithRealDE`
  - `TestResumeLeaseSIGKILLWaitsForExpiryBeforeReclaim`
  - `TestPredispatchSIGKILLRecoveryWithRealDE`

本地选择回归覆盖：

- 准备态答案只恢复一次，不重跑模型/工具；
- 当前授权、原发布和会话绑定；
- 工具边界后无工具续答、预算上限与撤权停止；
- journal 中不确定工具结果保守保留；
- JSON 检查点、并发恢复 exactly once；
- predispatch 缺租约、过期、错误版本等 fail-closed。

## 边界

真实 D/E 进程未启动，因此 4 个 SIGKILL 用例不计为通过。生产 G1、跨主机租约、
多实例原子恢复、TLS 和联合 UAT 仍待，R14 保持开发中。

## 真实 D/E 补跑

在 `main@b71e4c2` 使用 Go 1.26、Python 3.12 和独立的本机 D/E 子进程补跑。
此前跳过的四项全部通过，另验证了 Go 进程在调用提供方之前和之后被硬终止时的
恢复行为。共通过 5 个顶层用例和 6 个子用例，Go 包耗时 37.111 秒。

使用已安装 `ontoexec/requirements.txt` 的 Python 环境运行
`make check-r14-hard-exit` 即可复测。默认使用临时 JSON 和 SQLite 存储。
本次补跑未覆盖 MySQL、生产 G1、跨主机租约、TLS 或联合 UAT。

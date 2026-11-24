# R14-1B Go硬退出恢复与MySQL凭据落盘修复

日期：2026-11-24（北京时间）。基线main@eafca654cc61a323106be8bd910d10ca1afc9a5e（PR189）。

## 真实进程故障注入

TestTurnSIGKILLRecoveryAgainstRealDE启动实际Go子进程和独立Python D/E进程。
Go进程使用真实Server和持久Store，测试代理只控制HTTP边界；生产handler没有新增故障开关。
原Go进程通过Process.Kill强制终止，检查WaitStatus确认SIGKILL，而非关闭Store或正常退出。
重启Go沿用原端口和数据目录，再从公共会话recover接口查询D/E。

| 持久化 | 故障点 | 预期及证据 |
|---|---|---|
| JSON | D/E已完成，Go未收到结果 | 原Turn/消息恢复；服务仅调用一次、用量不增加、成功事件仅一次 |
| SQLite | 同上 | 同上，实际WAL存储重启 |
| JSON | 服务请求尚未转发提供方 | lookup UNKNOWN，409保留活动轮次，新聊天仍409，没有业务重试 |
| SQLite | 同上 | 同上 |

恢复后重复recover及继续流不新增业务，非所有者恢复404且不会请求提供方。
检查强制退出后恢复凭据和活动Turn真实留存，不依赖本进程内存。

## PR189审查修复

审查链接：https://github.com/Jacksonhuf/enterprise_ai/pull/189#discussion_r4674823594

sessionsRelationalEqual原先漏掉ActiveTurnID和PendingServiceTurn；只写凭据时
MySQL增量writer直接跳过，导致调用前凭据不持久化。现比较活动Turn及完整凭据。
TestSessionDeltaPersistsRecoveryOnlyChanges使用真实SQLite兼容SQL表执行MySQL增量writer，
检查数据库raw_payload，固定时间/标题/revision，只改活动Turn、凭据新增、凭据内容、凭据清除。
通过Go overlay使用基线writer时四场景均失败，修复后全部通过；不以只比较内存函数替代落盘断言。
TestMySQLSchema5RecoveryReceiptSurvivesReopen另走真实MySQL schema5关系Store：
分别提交活动Turn/凭据，关闭后重开并读取，再清除凭据。当前无专用DSN，保持未执行。

## 验证结果

- Go硬退出/关系SQL专项竞态回归：通过，含真实D/E与四个SIGKILL场景。
- 完整平台Go竞态回归：全部通过，含真实D/E和四个SIGKILL场景；API包28.877秒，applications包1.223秒。
- D/E门禁：40+92+9共141项通过，另9个subtests；R02接口矩阵通过。
- git diff --check：通过。

Go命令：`COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost GOGC=30 GOMAXPROCS=2 go test -tags=nomsgpack -p 1 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications`

D/E命令：`NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1`

## 当前进度边界

R14的服务验证路径已有只读恢复、真实硬退出和重复提交保护；R14仍开发中。
模型驱动多工具日志、同步D/E in-flight残留、真实MySQL/多实例、UI恢复入口另验收。
没有将SQLite兼容SQL称作真实MySQL，没有声称硬件断电、生产身份或生产UAT通过。
远端CI以实际GitHub运行记录为准；之前runner=0/steps=0不算CI验证通过。

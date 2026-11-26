# R13 原事件接收回执校验测试报告

日期：2026-11-26（北京时间）。基线：main@90a62bee74112da74993757c6b8128cb05056ec8，PR202。

## 目标与边界

修复D/E仅检查HTTP成功便删除待投递事件的问题。依据剩余执行计划批次3/R13及
contracts/api/fg-ae-v0.3.json的EventReceipt、AuditEvent、UsageEvent冻结契约。
D/E负责发送与本地重试文件，G负责接收端审计/用量写入与去重，无跨模块表访问。
修改限D/E发送端、测试、Makefile和开发文档，无G接口、前端、DDL或依赖变更。
正式设计入口仍为modules/ontologymodel/docs索引，不改变既有Go/Python工程边界。

## 实现

_post_event在HTTP状态检查后，验证HTTP200、JSON对象恰有两个契约字段、原event_id
一致及receipt_status为ACCEPTED/DUPLICATE。空/坏JSON、错事件、缺/多字段、未知状态
和202/204均不确认。初次发送未获得合法回执时，原事件进入既有outbox；重试失败保留
记录并退避，业务event_id和Idempotency-Key不重新生成。只有合法接收回执才进入
本地原子确认回写；回写失败/硬退出后仍可沿原ID重试并依赖G既有去重。

## 测试证据

新增27项Python专项，纳入make check-de：

| 场景 | 预期 |
|---|---|
| 两类事件×九种无效回执 | 保留同一队列ID/业务事件，增加一次重试；不能确认其他事件 |
| 空响应、坏JSON、204、带正确JSON的202 | 均不能清队列 |
| 两类事件×ACCEPTED/DUPLICATE | 原事件匹配时确认并清队列 |
| 初次错误回执后重试 | 原审计/用量事件入队，使用同event_id重试并凭DUPLICATE确认 |

测试直接引用冻结Schema，校验合法回执与实际生成的审计/用量事件，不仅校验本地实现。
既有事件回执测试与SIGKILL测试提供方同步返回契约内回执，不放宽生产验证。

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_event_receipts.py
```

27项通过；Python源码compileall及git diff --check通过。

真实联调新增TestDEOutboxWrongReceiptRestartAndGDuplicate：审计/用量×JSON/SQLite
四种组合。独立Python发送进程向真实Go接收端投递，测试代理在G已存储后将首次回执
事件ID改错；发送端保留。重开G存储并启用新的Python进程，再投原事件，G返回DUPLICATE，
发送端清队列，G审计/用量仍仅一条。代理只在测试存在，回执篡改不进入生产路径。
G部分为真实存储关闭/重开，不冒充Go进程SIGKILL；发送端为实际独立进程重启。

完整D/E命令（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

实际结果：108+123+9=240项测试及9个subtests通过，R02三项矩阵校验通过。
有既有测试框架弃用警告。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 105.710秒、runtime 4.887秒，其余平台及命令包通过），包含
本批四种真实Python→Go回执去重/存储重开场景，以及既有Go/D/E和SIGKILL恢复回归。
最终head远端CI另行核实并记录PR说明，不以本地测试推断远端CI通过。

## 开发进度与剩余事项

R13发送端原事件EventReceipt校验切片完成；整个R13仍部分交付。业务成功到首次入队
的事务缝隙、schema9真实MySQL同事务、生产多实例、生产身份/接收与后续消费验收保持
开放。当前没有专用MySQL DSN，未执行真实MySQL验收。接收回执只表示G已接收或去重，
不表示其他业务消费者已经处理，更不保证跨系统exactly-once。既有8次上限、调用路径
触发重试与单D/E运行目录限制不变，不按测试数或PR数推算产品完成率。

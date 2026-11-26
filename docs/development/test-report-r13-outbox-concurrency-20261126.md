# R13 D/E事件队列并发与原子落盘测试报告

日期：2026-11-26（北京时间）。基线：main@0c5a56ce5f1fec6634d89943a6e3649648a42de3，PR201。

## 目标与设计依据

修复D/E事件outbox重试回写覆盖并发入队记录、直接重写文件可能截断的问题。
依据剩余执行计划批次3/R13、现有audit-events/usage-events契约和G审计/用量接收边界。
模块写入权威不变：D/E只维护自己的重试文件，G负责接收端业务记录。修改范围为
ontoexec/app/fg_events.py、专项测试、Makefile和开发文档，无前端、A/B/C、DDL或依赖变更。
正式设计仍按modules/ontologymodel/docs索引读取，不将已有跨团队Go/Python基线差异
作为本批架构迁移授权。

## 实现

- 共享存储锁保护入队/读取/确认回写；独立非阻塞flusher锁保证同进程仅一个投递批次。
  网络I/O不持存储锁，长回调不会阻止新事件落盘。
- 每条记录有内部outbox_id，旧JSONL记录在投递前持久迁移。投递结果按内部记录ID
  与当前队列合并，保留投递期间新增记录，包括复用同一业务event_id的新增记录。
- 入队/迁移/确认均同目录临时文件、flush/fsync、os.replace，写盘失败保持旧队列。
  损坏JSON或非法结构不覆盖、不默默清空；未使用的临时文件正常异常路径清理。
- 未来next_at不提前重试；8次失败上限与失败记录留存不变。HTTP成功后、本地确认
  回写前退出，会按原event_id/Idempotency-Key重复发送，依赖接收方既有去重。

## 测试

新增15项专项：

| 场景 | 核查 |
|---|---|
| 投递期间入队，成功/失败、不同/相同event_id四种组合 | 新记录及时入队并在确认回写后保留；第二flusher不重复投递 |
| 8线程并发入队40条 | 记录和内部ID完整、无丢失/截断 |
| 入队/确认时replace或fsync故障四种组合 | 原文件字节不变；确认失败后沿同事件ID重试；临时文件清理 |
| 损坏JSON/错误根类型/无业务事件ID三种情况 | 入队、重试及计数均拒绝覆盖原文件 |
| 旧格式迁移、未来期限、8次上限 | 网络请求前记录ID已落盘；失败与未来记录继续留存 |
| 旧格式迁移落盘失败 | 不发送HTTP回调 |
| 真实HTTP、独立Python进程SIGKILL后重启 | 在收到HTTP成功、本地确认前实际SIGKILL；原队列完整；重启按同事件ID重投 |

专项只在测试进程中包装保存函数制造边界暂停，生产代码没有故障注入开关。
真实HTTP测试接收端为协议提供方，不把它视为真实G消费验收；Go完整集成另验收现有G链路。

执行命令（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

实际结果：81+123+9=213项测试、9个subtests通过；R02三项路由矩阵校验通过。
专项已纳入make check-de，Python compileall及git diff --check通过。框架有既有弃用警告。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 113.989秒、runtime 3.935秒，其余平台及命令包通过），包含
真实Go/D/E签名权限链路和此前SIGKILL恢复回归。没有专用MySQL DSN，真实MySQL专项
未执行。最终head远端CI另行核实并登记PR说明；本地通过不能代替远端CI或生产验收。

## 进度与限制

R13本地单运行实例事件队列的并发防丢与进程中断重试切片完成，整个R13仍部分交付。
业务成功到初次入队的事务缝隙、严格业务接收回执、真实MySQL schema9同事务、生产
多实例仍未验收。JSONL沿用独占运行目录，只支持单进程运行，线程锁不构成跨进程锁。
本批没有后台定时重试、凭据续期或硬件断电完整性承诺，也不声称跨系统exactly-once。
既有R11/R12/R19、R14等开放项不变，不按测试数或PR数推算产品完成百分比。

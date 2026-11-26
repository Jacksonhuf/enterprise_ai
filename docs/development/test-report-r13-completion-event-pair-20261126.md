# R13 完成事件组预投递持久化测试报告

日期：2026-11-26（北京时间）。基线：main@b7553f41a3c146335454c2d77a8e3a1161b66a8f，PR203。

## 任务与设计依据

目标：避免审计完成事件已发送、用量完成事件尚未持久化时退出导致后者缺失。
依据剩余执行计划批次3/R13及AuditEvent、UsageEvent、EventReceipt既有冻结契约。
D/E维护本地投递文件，G维护接收与去重权威；不跨模块访问Repository或业务表。
修改限ontoexec/app/fg_events.py、专项/既有回执测试、Makefile和开发文档；无前端、
A/B/C、DDL、依赖或G接口变更。正式设计按modules/ontologymodel/docs索引继承，
不擅自处理既有跨团队Go/Python架构差异。

## 实现

完成事件先生成审计/用量一组，再在一次本地原子文件提交中持久入队，之后调用既有
flusher尝试发送。单条enqueue复用同一个内部批量入口，保留存储锁和原子替换。
入队落盘失败不发送任何事件，原完整队列不变；不存在只落盘一条后发另一条的路径。
重试投递已经保存的业务event_id和内容，不重新生成事件；严格接收回执及接收去重不变。

所有初次投递均经过outbox：首次失败也计入8次上限并退避。另一flusher正忙时完成
事件组仍持久入队，当前调用可以不立即发送，后续沿现有调用路径重试；没有新后台调度。

## 测试证据

新增7项专项并纳入make check-de：

| 场景 | 结果要求 |
|---|---|
| 第一次回调前检查落盘 | 两条记录、同组业务标识、内容完整，正常成功后清队列 |
| fsync/replace两种入队故障 | 原队列字节不变，无任何HTTP回调，临时文件清理 |
| 审计/用量分别失败 | 仅失败条留存，首次失败计数1，重试沿原事件ID |
| 另一flusher正忙 | 完成事件组仍立即持久，旧批次回写不会丢掉新组 |
| 两次回调间真实SIGKILL | 审计已接收、用量未接收时杀发送进程，两条原记录保留；重启后审计DUPLICATE、用量ACCEPTED |

SIGKILL专项使用真实HTTP协议接收提供方与独立Python进程，检查实际退出信号-9。
接收提供方模拟契约内接收去重；不能据此宣称生产G已验收。既有完整Go回归另覆盖
真实G回执、JSON/SQLite接收存储重开去重及Go/D/E业务链路。本批没有新增生产退出开关。

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_completion_event_pair.py \
  ontoexec/tests/test_fg_event_receipts.py \
  ontoexec/tests/test_fg_outbox_concurrency.py
```

49项通过（7项本批专项、27项回执、15项队列并发/原子恢复）。既有回执专项调整为
按首次失败后的退避期限推进再重试，未放宽生产回执验证。

完整D/E门禁（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

115+123+9=247项测试、9个subtests通过；R02三项矩阵通过。有既有框架弃用警告。
Python源码compileall和git diff --check通过。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 112.471秒、runtime 3.593秒，其余平台及命令包通过），含
真实Go/D/E业务链路、严格回执/存储重开去重及既有SIGKILL恢复。没有专用MySQL DSN，
真实MySQL专项未执行。最终head远端CI另行核实并记录PR，不以本地结果代替远端CI。

## 任务进度与限制

R13事件组预投递持久化切片完成；整个R13仍部分交付。此原子提交只覆盖本地事件组，
不覆盖之前业务执行及之后G接收事务。业务执行成功到事件组首次入队之间仍有窗口，
尚未提交的事件组不能由本批保证恢复。真实MySQL同事务、生产多实例、身份与消费环境
验收仍未完成。事件ID仅生成并随本组落盘一次，不能据此声称跨重新执行自动生成的
另一组事件具有相同ID。单D/E独占目录、调用触发重试及非exactly-once边界继续有效。
既有R11/R12/R19、R14等未完成项不变，不按PR/测试数量推算产品完成百分比。

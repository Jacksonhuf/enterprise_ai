# R13 入队后确认故障与业务成功隔离测试报告

日期：2026-11-26（北京时间）。基线：main@8197649252521b0760d7d5d5635d9ddc95168090，PR204。

## 问题、设计依据与修改范围

处理PR204审查P2：完成事件组已经原子入队，HTTP投递也可能已被接收，但outbox最终
确认回写fsync/replace失败时，异常阻止save_completed，成功业务被标为UNCERTAIN。
后续同键请求被阻断，即使存储已恢复也不能直接获取原成功结果。
审查：[PR204 P2](https://github.com/Jacksonhuf/enterprise_ai/pull/204#discussion_r4703823189)。

依据R13批次3、既有完成缓存/执行日志与AuditEvent、UsageEvent、EventReceipt契约。
D/E保持各自本地记录权威，G继续负责接收去重。只修改fg_events.py、专项、Makefile
与开发文档，无前端、G接口、A/B/C、DDL或依赖变更。正式设计按既有索引继承，不进行
跨团队Go/Python工程迁移。

## 实现

首次持久入队保持在try之外；失败继续传播，没有事件回调，完成缓存不误记成功。
成功入队之后，flusher的OSError/ValueError只记录固定pending警告，不记录异常详情
或队列内容，不阻止调用方继续保存原成功业务结果。事件记录仍留在原队列，恢复后
沿同event_id和内容重试。同键请求先校验当前权限再命中成功缓存，不新生成事件，
不重执行业务。完成缓存自身若无法落盘，既有不明执行保护仍有效，本批不屏蔽该故障。

## 测试证据

新增7项专项并纳入make check-de：

| 场景 | 核查 |
|---|---|
| 确认回写fsync/replace故障两项 | 先真实保存事件组再注入确认故障；成功结果落盘、lookup COMPLETED、执行日志清除，同键只读缓存；原事件恢复后可投递 |
| 首次入队fsync/replace故障两项 | 错误继续传播；不发回调、无成功缓存，执行保持UNCERTAIN |
| 入队后OSError/ValueError两项 | 原事件组留存，业务成功结果保存，无同键业务重放 |
| 独立发送进程重启与真实HTTP | 首次两事件ACCEPTED后本地确认故障，业务成功缓存保存；新进程读缓存且不重执行业务，事件原ID重试得到两个DUPLICATE |

服务业务执行采用受控提供方，实际运行execute_service_execution、完成缓存、执行日志
和本地outbox代码。重启测试使用独立Python进程及真实HTTP，接收方为协议测试提供方，
不能视为生产G或真实业务系统验收。错误注入只在测试对确认写盘阶段生效，确保随后
完成缓存仍能写入，不把“整个磁盘持续不可写”错误场景描述为可以保存成功。

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_post_enqueue_failure.py \
  ontoexec/tests/test_fg_completion_event_pair.py
```

14项通过（7项新增、7项事件组保护）。警告检查确认不输出注入的私有异常详情。

完整D/E命令（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

122+123+9=254项测试、9个subtests通过；R02三项矩阵校验通过。有既有测试框架弃用警告。
源码compileall与git diff --check通过。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 110.723秒、runtime 3.900秒，其余平台及命令包通过），包含
真实Go/D/E、严格回执存储重开和既有SIGKILL恢复。没有专用MySQL DSN，真实MySQL专项
未执行。最终head远端CI另行核实并记录PR，不以本地结果替代远端CI或生产验收。

## 开发进度与限制

PR204所指出的后置确认故障覆盖业务成功缺陷已修复，R13仍部分交付。首次入队事务
缝隙、完成缓存本身不可写、真实MySQL同事务、生产多实例/身份/消费仍需分别验收。
单运行目录、有限重试、严格回执和不保证跨系统exactly-once的边界不变。既有R11/R12/
R19、R14等开放任务不因本次缺陷修复关闭，不按测试或PR数量计算产品完成百分比。

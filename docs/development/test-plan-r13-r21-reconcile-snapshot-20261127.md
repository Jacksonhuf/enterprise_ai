# R13/R21 对账汇总与明细单次取样开发测试报告

日期：2026-11-27（北京时间）。基线main@ffda65d81150228f5857e5473468d4aed4912ebc（PR215）。

历史状态：草稿创建时执行环境unavailable，编译、gofmt和测试均NOT_RUN。2026-11-27环境恢复后续接PR216原head完成gofmt与专项，完整门禁结果见下文；不沿用上一批结果。

## 任务与现有问题

依据剩余执行计划R13投递回执、R21可观测/告警治理，沿用Go G事件接收与运行治理权威及公开HTTP边界。当前reconcileOutbox先调用buildOutboxReconcileReport查询各条回执生成汇总/告警，再重新读取Store并再次查询回执生成items。对端状态改变或并发新增本地记录时，同一响应的checked/matched等汇总和items可能来自不同观察结果。

本批不修改对端协议、事件主体、身份授权、10秒期限或异常生命周期。保持上一批严格回执与重复缺口重开行为。既有Go F/G与新导入Python主体设计差异沿用已登记，本批不迁移工程。

## 实现

新增G私有sampleOutboxReconcile：只读取一次本地Outbox快照，对本次快照中本租户audit.mirror、DELIVERED且有引用的每条记录查询一次；该次结果同时更新汇总及其明细。PENDING/无引用保留SKIPPED，不查询其他租户或其他kind。并发新增记录留给后续调用。

公开reconcile使用同次取样生成的汇总与rows，再更新原对账状态和异常，不重新读取/查询明细。现有后台buildOutboxReconcileReport保持签名，通过同一取样实现返回汇总，后台查询次数仍为每条一次。明细DTO提为私有类型，原响应字段和空items行为不变；不将明细写入持久快照或新增Runtime字段。

这里只保证每个响应的两种投影使用同一组观察，不承诺所有远端回执在同一时刻读取或跨调用稳定；同一事件若有多条不同outbox记录仍按条目计数。全文件/队列容量和生产SLO未验收。

范围限outbox_reconcile.go、outbox_reconcile_state.go、新测试和本记录；无前端、专业模块、DDL或依赖变化。

## 专项覆盖与验证

新增3项专项，其中首项含3种受控对端变化场景：

1. 对端PRESENT→404、404→PRESENT、非法ID→合法：单条只查一次，汇总/明细/alert必须采用第一次观察。
2. 混合已投递/待投递/无引用/其他租户/其他kind：过滤、SKIPPED与汇总准确，每条符合条件的记录一次查询。
3. 第一次对端查询阻塞时并发新增本地已投递记录：首次响应不混入，下一次响应包含；核对查询数为1再2。

使用自有loopback HTTP对端与隔离验证Store；受控响应不冒充生产提供方。并发测试在失败路径也先解除阻塞再关闭自有HTTP服务，避免清理死锁。修改前对照与修复后实际验证见下文。

## 验证命令

Go1.26.0，先gofmt和diff检查，再执行专项：

```sh
cd backend/platform
env -u ALL_PROXY -u all_proxy \
go test -tags=nomsgpack -race -count=1 ./internal/platform/api \
  -run 'TestReconcileSummaryAndItems|TestReconcileSnapshotFilters|TestReconcileConcurrentArrival|TestPeerReceiptProbe|TestInvalidPeerReceipt|TestReconcileGapReopens|TestOutboxMirror|TestOutboxPeer'
```

完整门禁：

```sh
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

根目录再运行env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1。清除SOCKS变量只适用于本地验证环境，不修改项目依赖或生产代理。真实MySQL、多实例和生产SLO仍需专用验收。

## 进度

本批续接PR216，实现与专项已经验证；整体R13/R21仍部分交付，20个一级任务未关闭的口径不变。真实MySQL/多实例、生产SLO及联合UAT仍需专用验收。最终head远端CI与审查结果另行记录于PR；不以本地结果冒充远端CI通过。既有Go F/G与新导入Python主体设计的跨团队差异继续登记，本批不迁移工程，无前端/DDL/依赖或权限方案变更。


## 修改前对照与专项结果

同一新测试临时对照main@ffda65d的两个原对账源文件：3项顶层专项均失败（含
3种对端变化子场景，API0.853秒）。每条2次查询、混合记录每条查询2次，以及
并发新增混入明细但checked仍为1，均被确定性核对。对照后已恢复原工作文件，
没有把修改前代码带入最终验证。

修复后的新增专项及受影响对账/镜像/期限竞态回归通过（API2.961秒）。gofmt
同时规范测试格式与既有state文件末尾换行；完整回归使用恢复后的修复源文件。

## 最终完整门禁结果

状态：本批实现、gofmt、专项与本地完整回归完成。Go1.26.0（backend/platform）：

```sh
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

全部通过：API114.413秒、runtime3.558秒、cognara-dev3.428秒，其余平台及命令包
通过。新增单次取样/过滤/并发新增和既有严格回执、重复缺口、真实Go/D/E与
SIGKILL用例包含在完整回归中；没有把修改前预期失败当作最终门禁通过。

根目录：

```sh
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过，含矩阵和集成模式；仅有既有框架弃用警告。
gofmt、git diff --check通过。未提供专用MySQL DSN，不登记本轮真实MySQL通过。
本地验证命令清除SOCKS变量不修改依赖/生产代理。无前端变更，不登记新视觉验收。
最终head远端CI/审查与合并结果记录于PR216，整体R13/R21及20项未关闭口径不变。

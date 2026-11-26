# R13/R21 对账汇总与明细单次取样开发记录（待验证）

日期：2026-11-27（北京时间）。基线main@ffda65d81150228f5857e5473468d4aed4912ebc（PR215）。

状态：执行环境明确unavailable。代码与测试已准备，编译、gofmt、专项、完整回归均NOT_RUN；在真实验证完成前保持草稿，不登记PASSED或合并验收。

## 任务与现有问题

依据剩余执行计划R13投递回执、R21可观测/告警治理，沿用Go G事件接收与运行治理权威及公开HTTP边界。当前reconcileOutbox先调用buildOutboxReconcileReport查询各条回执生成汇总/告警，再重新读取Store并再次查询回执生成items。对端状态改变或并发新增本地记录时，同一响应的checked/matched等汇总和items可能来自不同观察结果。

本批不修改对端协议、事件主体、身份授权、10秒期限或异常生命周期。保持上一批严格回执与重复缺口重开行为。既有Go F/G与新导入Python主体设计差异沿用已登记，本批不迁移工程。

## 已准备的实现

新增G私有sampleOutboxReconcile：只读取一次本地Outbox快照，对本次快照中本租户audit.mirror、DELIVERED且有引用的每条记录查询一次；该次结果同时更新汇总及其明细。PENDING/无引用保留SKIPPED，不查询其他租户或其他kind。并发新增记录留给后续调用。

公开reconcile使用同次取样生成的汇总与rows，再更新原对账状态和异常，不重新读取/查询明细。现有后台buildOutboxReconcileReport保持签名，通过同一取样实现返回汇总，后台查询次数仍为每条一次。明细DTO提为私有类型，原响应字段和空items行为不变；不将明细写入持久快照或新增Runtime字段。

这里只保证每个响应的两种投影使用同一组观察，不承诺所有远端回执在同一时刻读取或跨调用稳定；同一事件若有多条不同outbox记录仍按条目计数。全文件/队列容量和生产SLO未验收。

范围限outbox_reconcile.go、outbox_reconcile_state.go、新测试和本记录；无前端、专业模块、DDL或依赖变化。

## 测试已准备，尚未执行

新增3项专项，其中首项含3种受控对端变化场景：

1. 对端PRESENT→404、404→PRESENT、非法ID→合法：单条只查一次，汇总/明细/alert必须采用第一次观察。
2. 混合已投递/待投递/无引用/其他租户/其他kind：过滤、SKIPPED与汇总准确，每条 eligible 记录一次查询。
3. 第一次对端查询阻塞时并发新增本地已投递记录：首次响应不混入，下一次响应包含；核对查询数为1再2。

使用自有loopback HTTP对端与隔离验证Store；受控响应不冒充生产提供方。并发测试在失败路径也先解除阻塞再关闭自有HTTP服务，避免清理死锁。未执行测试，不能宣称已复现或通过。

## 恢复后的验证计划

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

本批为未验证草稿，不计任务完成，20个一级任务未关闭的口径不变。PR215已在main，其通过结果不用于本批。环境恢复后从草稿head继续实际验证，再更新执行计划、接口/运维说明和最终报告，核对同一head CI与评审后合并。

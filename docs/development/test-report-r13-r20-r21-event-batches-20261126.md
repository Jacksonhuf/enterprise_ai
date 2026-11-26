# R13/R20/R21 每轮事件批量上限测试报告

日期：2026-11-26（北京时间）。基线main@fecfec460cb94412925847b7d1d2bc9fbba71b67（PR209）。

## 目标与实现

依据R20容量/故障及R13/R21事件投递计划，将D/E前台与后台每轮flush的HTTP尝试数
限制为DE_FG_EVENT_OUTBOX_BATCH_SIZE，默认20、范围1—200整数。无效值在应用
生命周期初始化前拒绝启动。成功与失败都占用名额，未来重试/耗尽记录跳过；未选中
记录不改次数，下次flush继续。并发入队与剩余记录按原有身份合并，保留原事件ID。
完成审计/用量事件组先持久化，存在旧积压时可留待后续投递。

改动仅涉及D/E事件/lifespan、专项测试、Makefile与开发/运维文档，无新依赖、DDL、
前端或G业务接口变化。严格回执、当前服务认证、有限重试和运行目录互斥保持原契约。

## 验证

新增12项Python专项覆盖：默认20条分轮排空50条、配置1条、未来/耗尽跳过、失败
消耗预算、并发新入队保留、完成事件组在旧积压后保留并投递、五种无效配置及启动
初始化前拒绝。专项12项通过（0.47秒）。

新增Go真实联调TestFGDEEventWorkerDrainsBacklogInBoundedBatches：独立D/E进程
以interval=1/batch=1消费预存3条事件，实际Go InternalHandler接收；仅轮询只读
health，验证相邻回调至少900毫秒、最终队列清空、原ID及顺序一致。专项通过5.329秒。
不是通过不断业务请求驱动队列，也不以单次health中间值推断分轮行为。

完整Python门禁：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过，含R02集成模式；仅有既有框架弃用警告。

完整Go竞态门禁（backend/platform，Go1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

全部通过，API127.539秒、runtime3.743秒，包含新增实际HTTP分批投递与既有恢复用例。
源码compileall、gofmt及git diff --check通过。最终head远端CI与审查结果另行记录在PR。

## 进度与未验收边界

每轮有限尝试切片完成，R13/R20/R21整体仍部分交付。不按测试或PR数量推算产品
完成百分比。该配置不是时间预算：全队列仍完整读取/解析、单HTTP仍可能等待，
不保证内存上限、端到端延迟或吞吐SLO。interval默认0，后台重试仍需显式启用；
耗尽记录不自动重置，不重放业务/模型。未提供专用MySQL测试DSN，本批不登记
真实MySQL通过；首次入队事务缝隙、生产容量实测、SSO身份/告警及多实例仍待验收。

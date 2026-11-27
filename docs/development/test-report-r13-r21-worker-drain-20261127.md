# R13/R21 后台投递退出等待测试报告

日期：2026-11-27（北京时间）。基线main@0e4efb361d9ee6439c9a1710c2c54ce72df2d954（PR217）。

## 任务、依据与范围

按剩余执行计划批次3/8，延续PR217的取消后确认已尝试结果，修复开发宿主取消
后台投递后直接关闭Store、没有等待当前tick结束的生命周期缺口。业务归属G2/G4；
正式入口为modules/ontologymodel/docs/00_current_project_baseline_index.md，能力
目录CAP-033/035及既有F/G交付契约。输入为宿主取消信号，输出为worker完成信号；
G仍拥有自身审计投递元数据，仅通过公开HTTP联系接收端，不访问A—E数据表。

改动限backend/platform的worker、开发宿主及相关测试，以及docs/development。
沿现有Go F/G工程，不迁移目录、引入独立Runtime或修改依赖；既有正式Python
主体设计与Go交付工程差异继续保持OPEN，不以本轮代码反向改变总体设计。
无前端、DDL、公开HTTP Schema、认证/授权、事件ID、回执或退避策略变更。

## 实现与验收标准

1. StartOutboxWorker新增每次调用独立的只读完成通道。禁用、无PlatformURL或
   预取消立即关闭；启用时goroutine退出才关闭。检查循环入口取消，避免积压
   tick在当前轮取消后继续调度。完成包括当前tick的确认提交尝试和自动对账退出。
2. cognara-dev在Store.Close之后注册worker取消/等待defer；后注册先执行，确保
   SIGINT/SIGTERM正常退出时先取消、完成HTTP关闭流程、等待worker，再关闭Store。
   信号监听在HTTP Serve之前注册，避免已可访问但尚未监听退出信号的窗口。
3. 所有既有测试宿主调用点保留完成通道，取消后等待再释放存储/接收端。MySQL
   门控测试仅适配清理契约；本轮无专用DSN，不计真实MySQL实测通过。

完成通道不是成功回执。写入错误仍按既有tick错误/待重试状态处理；取消即使保留
部分进度也记录tick错误。不排空全部PENDING、不改变原事件幂等ID，不撤销已被
远端接收的事件。宿主等待实际完成，底层存储/自定义Transport若不遵守取消，
可能超出HTTP五秒或确认context五秒；没有新增强制退出SLO。
SIGKILL、启动log.Fatal、超过HTTP自身关闭期限的活跃请求及正式生产宿主接入
不在本轮worker生命周期保证范围。

## 实际测试证据

新增3项顶层专项，扩展1项既有开发进程回归：

- 禁用、无对端、预取消三种配置返回时通道已关闭；刻意不提供Store，避免后台访问。
- 空闲worker在未发生首个tick前取消，完成通道正常关闭。
- JSON/SQLite各一组：自有实际G HTTP接收端接受第一事件；测试Transport在回执
  解析后、提交确认前阻塞body.Close。取消并留待执行tick，完成通道仍不能关闭；
  释放边界后等待完成，最终tick为delivered=1且取消错误。仅一次网络请求，没有
  下一事件/自动对账；关闭并重开存储，第一条DELIVERED，第二条PENDING/attempts=0。
  此为实际JSON/SQLite持久化与G接收链路，阻塞由测试夹具实现，不是MySQL/生产PoC。
- 自有cognara-dev测试进程：显式--demo的身份接口可用后发送SIGTERM，正常退出；
  不再仅用测试清理中的Kill结束。未显式demo的默认拒绝回归仍通过。

首次专项竞态通过：API1.916秒、开发命令4.541秒。完整平台门禁：Go1.26.0，
API116.320秒、runtime4.211秒、开发命令4.445秒，其余平台及迁移命令均通过，
包含既有真实Go/D/E及SIGKILL回归。完整门禁后将信号注册移至Serve之前，并改善
测试失败清理的HTTP客户端恢复，重新执行受影响worker/开发命令竞态专项（结果
为开发命令4.924秒、API1.985秒，均通过），未修改已通过的投递业务逻辑。

```sh
cd backend/platform
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications

# 最终信号顺序与测试清理复核
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=60s \
  ./cmd/cognara-dev ./internal/platform/api -run 'TestOutboxWorker|TestDevHost'
```

根目录D/E完整门禁：

```sh
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198项及9个subtests（12.02秒）+123项（6.90秒）+集成模式9项（0.54秒）全部
通过，共330项及9个subtests；R02契约矩阵通过，仅既有框架弃用警告。测试进程
局部去除SOCKS变量，未改项目代理配置或依赖清单；使用既有工具链/缓存。

## 开发进度及未完成验收

本轮R13/R21生命周期切片实现与本地回归完成，整项仍部分交付。一级任务未关闭
仍20项；R01专项已验收、R04设计完成，R05—R08代码完成但生产验收未关闭。
生产MySQL/多实例、正式宿主接入、真实SSO/模型、SLO/恢复/告警平台及联合UAT仍
需后续验证。本轮未提供专用MySQL DSN，相关真实组件门控测试未运行，不用SQLite
替代MySQL；无前端改动，不登记新视觉验收。最终head远端CI、审查与合并结果以PR
记录为准，本地测试通过不代表远端CI执行通过。

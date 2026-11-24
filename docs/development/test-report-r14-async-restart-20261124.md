# R14-1A 异步任务中断与重启恢复报告

日期：2026-11-24（北京时间）；基线main@ca2ace8f382af21e3a864e5544e2d5ee53eb5bc4。
开发顺序见[剩余任务执行计划](remaining-delivery-execution-plan-20261124.md)。

## 问题与修复

旧实现的PENDING/RUNNING跨进程退出后永久保留；迟到worker还能把启动前取消的任务
重新置RUNNING并执行。最初16项新回归中13项失败、3项终态保留通过。

fg_api在异步队列开启时取得Linux数据目录独占锁，启动核对遗留任务。
完整主体、服务、请求摘要和服务执行ID与可信完成记录一致时恢复其已保存结果；
不匹配或无记录则持久FAILED，retryable=false并注明需要核实，禁止自动业务重跑。
已有终态不改写；轮询/lookup/同键提交重放继续按当前授权控制。
启动前取消和worker认领共用锁，已取消或已认领记录不再启动执行。
任务文件临时写入、fsync及原子replace，写入失败保留旧完整文档。
文件锁由已接收worker复制持有，lifespan结束后worker仍活动时不会被第二实例误恢复。

## 本地验证

`NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1`

| 范围 | 结果 |
|---|---|
| 既有D/E门禁 | 40 passed，另9个subtests |
| 异步安全/隔离、恢复、取消、重启专项 | 88 passed（原69+新19） |
| 独立订单E→D→仓库SQL | 9 passed |
| R02接口矩阵 | 通过 |
| git diff --check | 通过 |

共137个顶层测试通过，进程内重复执行不二次计数。
新19项包含PENDING/RUNNING、已保存结果、授权撤销与跨主体拒绝、错误绑定、缺失摘要、
三个终态、第二运行实例拒绝、worker锁延续、取消后迟到worker、原子replace失败保旧。
硬退出用独立Python子进程在任务RUNNING之后os._exit(23)，新启动识别FAILED且不调用业务。
新增专项已加入Makefile和CI入口，测试同时隔离config/fg_api/fg_idempotency目录。

## 限制与后续

本轮仅交付R14-1A，不关闭R14整项。Go Turn重启、同步in-flight残留、生产多实例原子
幂等、共享数据库或分布式队列另验收。当前独占方案面向Linux单进程JSON队列，
不宣称多实例生产可用、硬件断电完整性或能够强制中断任意下游。
本轮没有重新运行全量Go/前端或真实SSO/C2/MySQL，F/G回调为夹具。
远端CI状态以实际运行记录为准；此前validation无runner、无步骤，未登记CI通过。

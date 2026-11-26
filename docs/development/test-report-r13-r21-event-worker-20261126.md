# R13/R21 显式启用的空闲事件重试测试报告

日期：2026-11-26（北京时间）。基线：main@479d3f763bf7c5c1f6074a2f05d1fa5155253955，PR207。

## 目标、设计依据与范围

依据R13有限重试/重启恢复和R21投递运维，为已入队事件增加空闲期间的定时投递。
D/E只处理自身audit/usage队列，G继续拥有接收和去重权威；不执行新的业务请求。
范围为D/E进程内事件线程、生命周期、测试、Makefile和开发/运维文档，无前端、G业务
接口、A/B/C、DDL或依赖变更，不新增独立调度服务。正式设计按既有索引继承，不迁移
跨团队Go/Python架构。

## 实现与边界

DE_FG_EVENT_OUTBOX_INTERVAL_SEC默认0关闭，显式1—3600整数启用，启动时读取。
初始化完成后首次等待一个间隔，再循环投递；无效配置启动失败。复用前台同一flusher
互斥、next_at、8次上限、严格EventReceipt和原事件ID，耗尽记录不重置。每轮异常
仅记录固定无敏感警告并等待下一轮，健康/排障CLI仍只读。

线程持有D/E运行锁副本，必须先有独占runtime才可启用。关闭取消等待、设置停止信号，
当前网络回调后不再派发下一条；已完成结果仍原子合并。主线程最多等待6秒，尚在排空
时锁保留至工作线程实际退出，新实例不能提前接管。该等待界限不强制终止网络请求，
实际排空时间可能更长；进程退出后的原队列仍沿既有崩溃恢复语义处理。

## 测试证据

新增13项Python专项：

| 场景 | 验证 |
|---|---|
| 默认关闭 | 不建线程、不取得运行锁、不创建队列 |
| 四种非法间隔 | 超界或非整数拒绝启用 |
| 缺少独占runtime | 启用失败 |
| 无业务请求的空闲投递 | 原文件由工作线程投递并确认 |
| 排空/前后台争用 | 前台不重复投递；关闭后只完成当前回调，下一条留存；旧线程未退出时新实例不能取得锁 |
| 轮次异常后继续 | 下一tick恢复，日志不含原始异常详情 |
| 退避与次数上限 | 只发送到期记录，未来和耗尽记录留存 |
| 首次tick前关闭 | 取消等待、不发送回调 |
| 线程启动失败 | 锁副本清理，无泄漏 |
| SIGKILL后新worker启动 | 实际独立进程在tick前被SIGKILL，原记录字节不变；新进程向真实HTTP提供方投递同ID |

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_event_worker.py
```

13项通过，6.97秒。SIGKILL测试接收方为契约提供方，不冒充生产G。排空超时仅在测试
缩短以验证锁保持，生产等待仍为6秒，没有生产退出/跳过回调开关。

新增Go真实联调TestFGDEIdleEventWorkerDeliversWithoutBusinessTraffic，启用1秒间隔，
在D/E数据目录预置合法待投递用量事件。只轮询只读health，不发业务请求，由真实D/E
进程的worker投递到实际Go G接收端，确认原事件且用量仅一条。专项通过，3.558秒。
使用现有服务凭据验证路径，不代表生产SSO/令牌轮换或多实例已验收。

完整D/E门禁（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

173+123+9=305项测试、9个subtests通过；R02三项矩阵通过，有既有框架弃用警告。
源码compileall与git diff --check通过。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 123.695秒、runtime 4.611秒，其余平台及命令包通过），包含
新增真实空闲投递及既有业务、回执、存储重开和SIGKILL恢复。最终head远端CI另行核实
并记录PR说明，不以本地结果代替远端CI或生产验收。

## 开发进度

R13/R21可选空闲事件重试切片完成，两个任务整体仍部分交付。默认部署不开启新线程。
首次入队事务缝隙、真实MySQL同事务、生产凭据/轮换/告警和多实例仍需验收；没有专用
MySQL DSN，不登记真实MySQL通过。不增加共享JSON多进程支持、耗尽重置或业务自动
重放，不承诺强制取消网络/跨系统exactly-once。既有R14、真实模型等开放项不变，
不按测试或PR数量推算产品完成率。

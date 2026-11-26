# R13/R21 outbox耗尽状态与只读健康快照测试报告

日期：2026-11-26（北京时间）。基线：main@0b604649a3aed17df6f56533c50d2789ac39334e，PR205。

## 目标与设计依据

修复outbox_pending排除已耗尽记录，导致仅检查pending=0便误判事件全部投递的盲点。
依据剩余执行计划R13“失败可查”、R21运行指标及现有8次重试留存策略。D/E只汇总自己
的队列，G审计/用量权威、事件/回执Schema和业务数据不变。修改限D/E事件/健康接口、
联调脚本、测试、Makefile和开发/运维文档，无前端、A/B/C、DDL或依赖变更。
正式设计按现有索引继承，不因本批跨团队Go/Python基线差异进行架构迁移。

## 实现与接口

同一存储锁内读取一次队列，以同一时钟采样分区：

| 字段 | 含义 |
|---|---|
| outbox_total | 全部记录数 |
| outbox_pending | 未达8次上限，沿用既有语义 |
| outbox_retry_ready | pending中已到next_at |
| outbox_retry_waiting | pending中仍处于退避等待 |
| outbox_exhausted | 已达8次或以上的留存记录 |
| outbox_delivery_status | EXHAUSTED优先，其次PENDING；真正无记录才CLEAR |

GET /healthz进程status=UP与投递状态分开。损坏/不可读队列返回HTTP503、DEGRADED与
UNAVAILABLE，不伪造零计数，不回传事件、凭据或原始异常。快照不迁移旧格式、不写盘、
不调用回调。ready仅表示时间到期，不代表未被flusher发送或已经消费。

联调脚本只在CLEAR且五项计数均明确为整数零时认定队列清空，拒绝耗尽、缺字段和
类型错误的快照；不再仅凭pending=0通过。联调判断函数有直接回归，本批没有单独运行
完整部署smoke或新增生产告警阈值。既有Go mirror worker运维文档补充D/E的区别。

## 测试证据

新增17项Python专项：空队列、到期边界/等待/全部耗尽/混合状态四种分区、8次真实
失败转耗尽且不额外投递、健康响应隐私和无副作用、两种损坏文件、读取权限错误，
以及七种联调误判输入。验证两条计数恒等式与旧格式队列字节完全不变。

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_outbox_metrics.py
```

17项通过。新增Go集成TestFGDEOutboxHealthExhaustionAndCorruption实际启动独立D/E
HTTP进程，在测试目录分别放入耗尽记录、损坏队列、空队列，检查EXHAUSTED/503
UNAVAILABLE/CLEAR转换、敏感内容不返回、未触发G用量事件。数据注入只在测试目录，
生产没有重置/篡改队列接口，不能外推生产故障环境已验证。

完整D/E门禁（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

139+123+9=271项测试、9个subtests通过；R02三项矩阵通过。有既有框架弃用警告。
Python compileall与git diff --check通过。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 104.688秒、runtime 3.646秒，其余平台及命令包通过），包含
新增真实D/E健康快照及既有业务、回执去重和SIGKILL恢复。最终head远端CI另行核实并
记录PR说明，不用本地结果替代远端CI或生产验收。

## 开发进度与限制

R13/R21完成摘要级队列失败可见性与联调误判防护；两个任务整体仍部分交付。生产告警
接线、安全逐事件排障/恢复工具、真实MySQL同事务及多实例等仍待。没有专用MySQL DSN，
不登记真实MySQL验收通过。CLEAR仅说明本地没有记录，不证明所有业务消费者已消费；
UP不代表投递健康，读探针也不触发耗尽记录重试。既有R14及身份/真实模型等开放项不变，
不按测试或PR数量计算产品完成率。

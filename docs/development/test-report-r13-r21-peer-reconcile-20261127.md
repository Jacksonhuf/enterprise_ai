# R13/R21 对账回执绑定与重复缺口测试报告

日期：2026-11-27（北京时间）。基线main@649589d14b0beeb0a304ecdeea0de682b4f56cb4（PR214）。

## 任务、依据与范围

依据剩余执行计划批次3/8、G事件接收/运行治理职责及当前delivery_receipt.go查询
响应。正式设计入口沿modules/ontologymodel/docs/00_current_project_baseline_index.md。
既有Go F/G与新导入Python主体设计的跨团队差异继续登记，本批不迁移工程。

修复probe仅凭PRESENT计matched、未核对原event_id与producer的问题；防止错误
回执清除告警。该GET查询响应为event_id/receipt_status/producer，与写入的冻结
EventReceipt不同；不修改服务端响应或新增API，不把查询形状冒称另一份冻结Schema。
写入权威仍为G Store，跨模块仅使用公开HTTP，不访问专业模块表。

范围限Go对账请求、G outbox私有字段解析复用、对账异常更新、测试与开发文档。
无前端、A/B/C、DDL、依赖、业务权限或身份方案变更。

## 实现

HTTP200且单个完整三字段对象、原ID、PRESENT、producer=G才matched。404保持
missing；其他状态、错误/未知/重复成员、错误类型、多值/畸形、超过1MiB或截断
响应为unreachable，不能当missing或matched。禁止重定向，不回显对端正文；
保留10秒请求期限、较早父期限/取消及ServiceAuth。现有镜像EventReceipt解析
复用同一G私有字段解析器，仍走自己的两字段/状态校验，不混同两种回执。

额外复现：告警恢复后再次缺失，原异常仍RESOLVED。修复为同ID重新OPEN，更新
发生时间和revision；ACKNOWLEDGED维持原处理，其他租户不更新。未新增状态或
重放/重置接口，对账不改变对端审计数据。

## 专项证据

新增4项顶层专项、42个具名子场景：

- 33种HTTP响应矩阵：合法/顺序空白/404；外来或缺失/类型错误ID与生产者；缺失/
  类型错误/错误状态；未知/重复成员；多值/垃圾/数组/null/空；201/202/204/403/500；
  1MiB边界、超限、截断有效前缀；错误不泄露对端内容。
- 实际HTTP重定向：目标即使给出正确PRESENT也不能跟随，目标请求数为0。
- 实际Go公共API/服务入口：先正常镜像接收，再依次缺失、外来ID、错误生产者、
  恢复、再次缺失、再次恢复。核对missing/unreachable/matched、异常OPEN/RESOLVED，
  显式开启COGNARA_OUTBOX_RECONCILE_FAIL_READY后核对DEGRADED/UP。对端审计一次。
- 3种异常原状态（OPEN/ACKNOWLEDGED/RESOLVED）：版本/新发生时间、人工确认保留、
  同ID跨租户行保持原状态，不创建重复异常。

在本轮probe修复后、重开修复前，重复缺口的missing-again阶段确定性失败：预期
OPEN而实际RESOLVED（API0.957秒）。修复后专项与受影响镜像/期限竞态回归通过
（API2.900秒）。已有期限夹具补齐查询实际三字段，不放宽生产校验适配错误夹具。

```sh
cd backend/platform
env -u ALL_PROXY -u all_proxy \
go test -tags=nomsgpack -race -count=1 ./internal/platform/api \
  -run 'TestPeerReceiptProbe|TestInvalidPeerReceipt|TestReconcileGapReopens|TestOutboxMirror|TestOutboxPeerRequests|TestOutboxPeerResponseBody'
```

## 进度与边界

本批对账与重复告警切片完成后，R13/R21整体仍部分交付，20项一级未关闭口径不变。
回执只是接收端观察，不证明所有下游消费；真实MySQL、生产多实例/SLO/告警平台
与联合UAT继续待验收。没有专用MySQL DSN，不登记本轮真实MySQL通过。无前端
改动，不登记新的视觉/浏览器验收。ACKNOWLEDGED的其他生命周期保持既有语义。
完整门禁实际结果见下文；最终head远端检查与审查结果记录于PR。

## 最终完整门禁

Go1.26.0（backend/platform）：

```sh
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

全部通过：API121.187秒、runtime3.753秒、cognara-dev3.498秒，其余平台及命令包
通过，含新增33种协议边界、重复故障生命周期以及原镜像严格回执/期限、真实
Go/D/E/SIGKILL回归。

根目录：

```sh
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过，含矩阵及集成模式；既有框架弃用警告不变。
gofmt、git diff --check通过。仅在本地测试进程清除SOCKS变量，未修改依赖或生产
代理配置。没有专用MySQL DSN，不登记本轮真实MySQL通过。

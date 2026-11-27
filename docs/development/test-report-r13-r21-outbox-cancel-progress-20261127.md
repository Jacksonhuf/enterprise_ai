# R13/R21 取消投递后的已知进度测试报告

日期：2026-11-27（北京时间）。基线main@b7b6b625ecda1e5c928f48bb6962bc91d8a4935e（PR216）。

## 任务、依据与边界

按剩余执行计划批次3/8及G事件投递/运行治理职责，修复取消后继续遍历网络投递、
已取得回执或失败次数因使用取消context无法提交的问题。正式设计入口沿
modules/ontologymodel/docs/00_current_project_baseline_index.md。G仍为投递元数据
写入权威，只经公开HTTP联系对端，不访问专业模块表。沿既有Go F/G工程，既有
Python主体设计差异继续登记，不迁移架构。

范围限Go outbox_admin、自动对账边界、新专项与交付文档。无前端、A/B/C、DDL、
依赖、业务授权或回执Schema变更；不继续业务/模型执行，不新增重放/重置接口。

## 实现

- 预取消flush在存储访问前返回；每条网络派发前检查取消，观察取消后不开始下一条。
- HTTP路径以WithoutCancel保留调用方值、派生5秒持久化context合并已尝试结果。
  取消后不推进未尝试/无审计引用记录；并发入队仍保留。保存成功才计delivered，
  保存失败返回0和存储错误；保存成功后仍返回父context错误，不伪报正常完成。
- 无HTTP对端的既有验证模式不变；其提交错误也不返回正确认数。
- 自动对账预取消不开始；取样中父context取消则不发布新观察/改异常。使用自己的
  10秒探测context，保留父context作取消判断，自身探测超时仍按原规则处理。

持久化5秒只是context期限，遵从具体存储、锁和文件系统的支持，不是强制终止
fsync或保证进程硬退出/Store关闭后必然确认；本批没有新增worker shutdown join。
已经发出的请求可能被对端接收，无法以调用方取消撤销；重试必须保留原ID并去重。

## 专项证据

新增5项顶层专项，含四种存储/回执组合与两种自动观测场景：

1. JSON/SQLite×有效/错误回执：实际G接收端接收事件，响应体关闭时触发父取消，
   同时向发送Store追加新事件。只启动1次请求；已接受回执记DELIVERED，错误回执
   保存PENDING/attempts=1/退避；未尝试、无审计引用和并发新增不推进。关闭/重开
   Store后核对状态，再沿原ID重试；对端审计去重，发送端没有重新创建原审计。
   此为存储重开证据，不冒称本批实际SIGKILL或MySQL验证。
2. 预取消flush刻意不配Store，证明在存储之前停止。
3. 实际G已接受事件后，只在自有临时JSON存储制造rename失败，确认返回零计数与
   错误，源内存状态仍PENDING、对端审计已存在；不将网络成功误作本地确认成功。
4. 预取消自动对账刻意不配Store，不启动新观察。
5. 自动对账的有效/非法回执读取完成时取消父context：保留上一次快照和异常，既
   不误清旧告警，也不因中断观测制造新告警。四组合另验证取消后无自动探测派发。

修改前在主干原实现运行四组合，全部确定性失败：成功回执progress=0且ctx取消，
错误回执后仍开始其他请求（API0.759秒）。修复及全部新增专项/受影响镜像/期限
竞态通过（API2.390秒）。服务凭据均为fixture，HTTP服务/文件故障仅在自有测试
资源内；默认HTTP客户端在测试后恢复，不涉及用户数据库或真实秘密。

```sh
cd backend/platform
env -u ALL_PROXY -u all_proxy \
go test -tags=nomsgpack -race -count=1 ./internal/platform/api \
  -run 'TestOutboxFlushCancellation|TestOutboxFlushAlreadyCanceled|TestOutboxFlushCommitFailure|TestAutomaticReconcile|TestOutboxMirror|TestOutboxPeer'
```

## 进度与限制

本批切片完成后R13/R21整体仍部分交付，20项一级未关闭口径不变。首次业务提交到
入队事务缝隙、真实MySQL/多实例、生产停机/SLO/告警平台及UAT待验收。无专用
MySQL DSN，不登记本轮真实MySQL通过。无前端变更，不登记新的视觉验收。
完整门禁结果见下文；最终head远端CI与审查结果在PR记录，不以本地通过冒充远端
CI或生产验收。

## 最终完整门禁

Go1.26.0（backend/platform）：

```sh
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

全部通过：API113.645秒、runtime3.531秒、cognara-dev3.616秒，其余平台和命令包
通过，含本批取消/提交故障/自动观测、既有严格回执/单次取样以及真实Go/D/E、
SIGKILL回归。

根目录：

```sh
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过，含矩阵和集成模式；仅有既有框架弃用警告。
gofmt与git diff --check通过。仅在本地测试进程清除SOCKS变量，未改依赖或生产
代理。专用MySQL DSN未提供，真实MySQL/生产验收未计通过。

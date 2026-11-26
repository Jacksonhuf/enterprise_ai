# R13 G镜像原事件回执校验测试报告

日期：2026-11-27（北京时间）。基线main@a561735e7af180d6f07431ee9a1ccb39ef7ca774（PR213）。

## 目标与设计依据

按剩余执行计划批次3/R13及冻结contracts/api/fg-ae-v0.3.json的EventReceipt，
修复G镜像发送端仅检查2xx和receipt_status、未验证原event_id便确认DELIVERED
的问题。G保持事件/回执写入权威；只经公开HTTP对端协作，不读取A—E内部表。
正式G1/G2边界沿modules/ontologymodel/docs/00_current_project_baseline_index.md；
既有Go F/G与新导入Python主体设计的跨团队差异沿用登记，本批不迁移工程。

范围：Go outbox_deliver.go、已有期限测试夹具、新专项及开发文档。无前端、D/E
专业实现、DDL、依赖或业务权限变更。沿用现有EventReceipt，不发明新接口/字段。

## 实现

仅HTTP200、单个对象且恰含event_id/receipt_status、原ID一致、状态ACCEPTED或
DUPLICATE才确认。Token级解析拒绝重复成员，包含相同值重复；拒绝缺字段、
错误类型、未知字段、多值和畸形JSON。响应最多1MiB，多读1字节检测超限，防止
1MiB截断处恰为有效前缀而误确认。空原事件ID不接受。

不跟随重定向；复制当前HTTP客户端配置并为该次请求设置拒绝跳转，保留传输与
超时配置且不修改共享客户端。非200和非法回执返回受控错误，不回显对端正文或
任意字段。现有10秒请求期限、服务认证、原幂等键、G失败退避路径保持。

## 专项证据

新增3个顶层测试、32个具名子场景：

- 30种HTTP回执矩阵：正确/重复回执及字段顺序/空白；外来、缺失、空、null/数值
  ID；缺失/null/数值/未知/大小写状态；未知/重复成员；多值/尾部垃圾/空/数组/null/
  畸形；201/202/204/500；恰为1MiB、超限及截断有效前缀。错误不泄露对端内容。
- 实际HTTP307重定向到返回合法回执的目标，确认目标请求数为0、发送失败。
- JSON和SQLite两种发送存储：实际G接收端先ACCEPTED，代理回错误ID，发送端
  保持PENDING、attempts=1与退避。关闭/重开存储后核对原outbox_id/event_id/次数/
  期限，再以测试专用时间推进重试；收到原ID DUPLICATE后才DELIVERED。接收端
  审计一次，发送审计未重新创建。是存储重开证据，不冒充本批实际SIGKILL或MySQL。

实际接收端使用既有InternalHandler与隔离Store，服务身份不依赖演示浏览器身份。
已有期限测试的模拟回执补event_id，符合原冻结Schema；不能放宽生产校验来兼容
不完整夹具。专项及受影响期限回归竞态通过（API2.361秒）。命令：

```sh
cd backend/platform
env -u ALL_PROXY -u all_proxy \
go test -tags=nomsgpack -race -count=1 ./internal/platform/api \
  -run 'TestOutboxMirror|TestOutboxPeerRequests|TestOutboxPeerResponseBody'
```

## 完整门禁与进度

最终结果见下文。沿用上一批验证方式，仅在本地测试进程清除缺少可选socksio依赖
的SOCKS代理变量，不修改依赖/生产配置。无专用MySQL DSN，不登记本轮真实MySQL。
本批切片完成后R13仍部分交付：首次入队事务缝隙、真实MySQL/生产多实例及投递
SLO继续待验收，20个一级任务未关闭口径不变。超时/错误回执不证明远端未接收；
原ID重试与接收去重必须保留。有效回执也不证明所有下游消费或跨系统事务完成。
无前端变更，不登记新的视觉/浏览器验收。最终head远端CI与审查记录于PR。

## 最终完整门禁

Go1.26.0（backend/platform）：

```sh
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

全部通过：API118.340秒、runtime3.731秒、cognara-dev3.765秒，其余平台及命令包
通过；新增严格回执/重开存储/重定向及既有真实D/E、SIGKILL与期限用例已包含。

根目录：

```sh
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

198+123+9=330项及9个subtests通过，含R02矩阵和集成模式；仅有既有框架弃用警告。
gofmt、git diff --check通过。未提供专用MySQL DSN，不登记本轮真实MySQL通过。

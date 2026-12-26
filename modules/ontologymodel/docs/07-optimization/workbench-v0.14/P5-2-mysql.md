# P5-2 · 履约及时率正式取数与 MySQL 验收

2026-12-25 · ABC 提供方及本机真实组件 PASSED。使用隔离标识，原供应链资产与事实只读。[P5 进度](P5.md#p5-2-实施记录) · [F/G 交接](interfaces.md#p5-指标交接建议) · [业务问题](supply-chain-issues.md#业务指标专项)

## 存储及授权

- 经确认先备份本机 MySQL 8.4.11 的 cognitive_platform_metadata。迁移前 32 张 InnoDB 表，备份文件位于本机 `%LOCALAPPDATA%\T04Backups\P52-20261225-134613-8cf37a90\metadata.sql`，2,735,157 字节。SHA-256 为 `61DE86424688B30211A8EC5F2472E9F409EC8CE7BCC187621B5DF33FFD882F44`。备份完整性已复核，恢复演练 NOT_RUN。
- 显式执行 [003_create_metric_review_event.sql](../../../scripts/migrations/b2/003_create_metric_review_event.sql)。迁移后 33 张表。既有 B2 专业账号只增加新表 SELECT、INSERT，复核通过。保留 TERM 审核表及既有工作稿、专业版本、A1、A6 结构。应用启动不迁移。旧版固定表数或授权快照只适用于对应基线。
- 每个 METRIC 精确专业修订分别写 DEFINITION 和 RESULT，按稿件摘要、稿修订和用途唯一。审核有效性仍由可信宿主独立核验。审批记录、历史专业版本、请求回执及撤销记录保留追溯。需要回退接入时撤去新增装配并停止新发布，先核查在用版本和依赖。未执行删表、回灌或授权回收。

## 复验路径

使用 [p52_metric_mysql.verify](../../../backend/tests/integration/p52_metric_mysql.py)，复用 [P4-2 映射验证](../../../backend/tests/integration/p42_mapping_mysql.py)及[临时 Ontop](../../../backend/tests/integration/p42_private_ontop.py)。真实组件为 MySQL、JDK 17.0.20.1、Ontop 5.5.0。TestClient 调用 ABC HTTP 路由，开发宿主通过已登记的本机操作者与应用双身份授权。业务查询仅经 C2 及只读 Ontop，测试夹具独立对照源系统、模拟事实库及业务明细。不在仓库保存凭据。

1. 在本机已授权的验证环境加载受保护连接和双身份，分别注入 A1/A6、B2、A5、C2、只读 B1/C1、业务只读连接和审核核验器。在 private_ontop 上下文内调用 `verify(run, auth, verifier, readonly, mappings, runtime, channels, host, connect, metrics_db)`，run 取新的 p52-test- 加 8 位十六进制串。使用启用断言的 Python。环境专属凭据、授权及进程启动由外层控制，普通 pytest 不执行此入口。
2. SC-01 取 P-N、STRATEGIC、按有效承诺日期、2026-06-01 至 2026-07-01 左闭右开。行键 OTD-JUNE-N，批次 t04-otd-20260702-v1，物化版本 otd-be11-v1-candidate 对应本次审核口径。单位 PERCENT 对应 %。逐笔核对四笔订单及各自获选承诺，3 笔及时、1 笔迟交。只读对照摘要为 `296665a4ccea326a1ff7134382af98bcbf60c18800014bccb00faaef4aebd669`。
3. 用独立 A5 映射核版、发布并启用 C2，核对分子、分母和原值。再通过指标工作台保存、发布、用相同键重试。重建 ABC 服务，回读原表单、版本及正式列表，再调 /bindings/check 与 /result。第二轮同时重建开发审核适配器，重新加载业务对照。未重启 MySQL 或操作系统。
4. 两轮均拦截错误单位 EA（403，读取次数为零），正确请求各触发一次正式结果读取，得 75.00，与 3 ÷ 4 一致。回执经本机受保护存储写入并回读。原始值 75.0000 按两位小数显示。没有使用 A5 预览值作为正式响应。

| 独立标识 | B2 对象 / A1 资产 | C2 正式取数回执 |
|---|---|---|
| p52-test-8cf37a90 | b1b8e2774368485692f533f9fb925f5c / 9e3895f5185d430799c1e2de6c1160dc | p52.795c63baa04f24408186802ea7a328678cc7880cc84de6d47263f75a85bbdb52 |
| p52-test-b45b01a7 | fb3948f673c6470dae88e72a26fb97bd / f9ed057b7a4c4a498be59075ddf06ff0 | p52.f18ff222fab05a3ecfd78392e02b7c4fb687f1afa57a97c70e8f688bf9d17596 |

## 收尾与限制

只读复查两稿均为专业版本 1、无待确认请求，共四条审核记录。两资产 A6 修订 1 为 EFFECTIVE、修订 2 为 INACTIVE。两条独立映射均为代次 2 REVOKED，C2 current_revision 均为空。临时进程 9196、19360 已关闭。迁移前原有映射与配置的 40 项摘要比对一致，原结果行及明细对照未变。

测试资产不作为页面常驻数据。真实验证仅覆盖同一物化批次、同一切片。换版、并发重试和拒绝分支另见[隔离测试](../../../backend/tests/contract/test_p52_metric_publication.py)。多批次、跨粒度重算、Go/Vue/G 正式接入、D/E 执行均未据此验收。

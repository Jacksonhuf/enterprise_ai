# P4-2 · 关系映射、MySQL 与 Ontop 验收

2026-12-25 · [实施结果](P4.md#p4-2-实施结果) · [J08 / J10 提供方](../../../contracts/A5_workbench_provider.md) · [业务核查基线](P4-supply-chain.md) · [统一问题清单](supply-chain-issues.md#资源与映射)

## 验收结论

| 证据 | 范围与结果 |
|---|---|
| PASSED · 真实组件 | 本机 MySQL 8.4.11、JDK 17.0.20.1、Ontop 5.5.0。FastAPI TestClient 通过 ABC 提供方调用目录、回读、检查、保存、核版、运行状态、执行、对账、撤销、受控预览。复用 C1 结构发现。三组均对照固定业务样本 |
| PASSED · 原绑定只读对照 | 原 OTD 的受保护来源记录、B2 绑定指纹、快照摘要、贡献证明、行键、批次、A5 正式代次和映射内容摘要一致，检查时在审核有效期内。4 个订单与选定承诺的组合互异，其中 3 个合格。未重新审批或改写原绑定 |
| PASSED · 隔离契约 | /bindings/check、/facts、/result 经 B2/C2 服务和隔离的拥有方端口验证。独立覆盖供应链和其他业务样本、越权、过期、回执和依赖失配。真实组件部分只用 /query 验证物理取数 |
| NOT_RUN | 原生产式 /facts 或 /result 远端全链、正式 Go/Vue/G 与集中审计、Neo4j、备份恢复演练。原绑定不授权新测试映射。没有将临时部署冒充获批部署，没有重算指标或汇总不同口径 |

## 备份与最小增量授权

本机实例摘要 `6b9d0cbbf615`，平台元数据库 `cognitive_platform_metadata`，32 张 InnoDB 表。建表和迁移均无需执行。授权前单事务备份，核对导出成功、32 张表结构和前后校验值。文件保留在本机，不进仓库。

- `%LOCALAPPDATA%\T04Backups\P42-20261225-114409--5b62a\` 内有 metadata.sql、manifest.json、verified.json。
- metadata.sql 共 1,927,176 字节，SHA-256 为 `1939DB1E57558F840B8BC1B5E5D7BC163D9F70112BFE8002FC8E1A1670115993`，收尾时已复核。
- 原 A5 账号增加 a5_mapping 的 INSERT 和 current_revision 更新、a5_mapping_revision 的 INSERT、a5_mapping_formal 的 INSERT 和 revision/generation/status 更新、a5_publish_operation 的 SELECT、INSERT 和 published/finished/failure_code 更新。
- 原 C2 账号增加 c2_runtime_config 的 INSERT 和 c2_runtime_slot 的 last_revision 更新。保留原指针和状态权限。未授全库写、删除或 DDL。专业账号增量授权已保留。Ontop 仅使用各自独立的事实只读身份。
- 测试范围为 Windows 操作员与本机开发应用双身份。初始化映射只读，写入限定独立测试编号。路由审计在进程内核对，C2 读取回执和范围证明摘要使用本机受保护存储。未修改 G 或全局策略。

## 班次先行，再扩展库存和订单履约

三组映射编号前缀均为 `p42-test-5b62a1fc-`。对照原候选修订 1，另存新名称、新标识。按真实表结构检查。A5 候选修订、正式发布代次和 C2 配置修订在成功启用时均为 1。

| 后缀 | 原映射 | 资源 / 项 | 操作及受控取数 |
|---|---|---|---|
| shift | t04-work-center-shift-name | 1 / 2 | PUBLISH 后 PUBLISHED_NOT_ENABLED，运行指针为空。ENABLE 后 ENABLED，发布代次仍为 1。SHIFT-WC-N1 的 shift_name 为 DAY |
| stock | t04-stock-facts | 2 / 18 | PUBLISH_ENABLE 成功。INV-01 的 on_hand_qty 为 50.0000，IN-01 的 quantity 为 15.0000。两次独立读取，未相加 |
| result | t04-otd-result | 1 / 15 | PUBLISH_ENABLE 成功。OTD-JUNE-N 的 qualified_count 为 3、eligible_count 为 4、value 为 75.0000，分母大于零且比例一致 |

各次发布或启用均用原操作号回查和重试，合计 4 条操作记录全部完成，无失败码。仅启用动作自身不写发布标志。三组均验证越界主体返回 403。测试对照使用固定表列和参数化只读查询，独立核对每个值。应用路径由 C2 编译结构化请求，经 Ontop 转换执行，不提供 SQL 回退。

每次装载前核对组件版本、映射及本体。仅在本机回环地址运行临时端点，默认路径不可访问。预检要求返回一个授权主体，并核对实际转换计划限定目标表、键、条件和条数。临时进程 17572、14728、23496 均已关闭。Docker 未使用。

## 收尾与复验

三个测试映射均已撤销，正式修订 1、代次 2、REVOKED。撤销后触发旧配置读取并确认拒绝，C2 为 INVALIDATED，current_revision 为空，last_revision 为 1。重新连接核验一致。未删除测试版本、操作或运行记录。后续核查供应链覆盖率应排除这些标识。

32 张表中仅上述 6 张 A5/C2 表校验值变化。既有映射、正式指针、候选快照、运行指针和配置的 22 条原记录摘要均未变。原发布操作表为空，新增的 4 条均属于本轮。未执行供应链初始化、业务库写入或图操作。

- [实库驱动](../../../backend/tests/integration/p42_mapping_mysql.py)的 exercise 接收独立 run、样例名、阶段、身份、审核验证器、只读及专业连接工厂、业务只读通道和临时宿主。check 只核对输入，run 执行并在 finally 撤销，stop 用于中断后收尾，verify 独立回读。再次实写须另选新编号并确认授权。
- [临时宿主](../../../backend/tests/integration/p42_private_ontop.py)整理自本次验证。由已登记环境注入按只读角色隔离的 Java 环境，在 private_ontop 上下文中每组创建一个宿主。仓库不含凭据、授权签发或自动启动入口。整理后做了导入检查，未再次启动组件或写库。读权限调整后重新执行了三组 check、verify。
- [新增隔离契约](../../../backend/tests/contract/test_p42_mapping_workbench.py)在模块目录设置 PYTHONPATH=backend/src 后执行 `python -B -m pytest -q -p no:cacheprovider backend/tests/contract/test_p42_mapping_workbench.py`，13 项通过。合并 25 个测试文件共 591 项通过，含 C1、A5、C2、B1、B2、发布编排、ABC 装配和工作台回归。旧 A5 的 17 项按 SCU-26 在临时目录加载 Git 原始 LF 文件，先确认与工作区只差换行。Starlette TestClient 提示 httpx 弃用，合并运行另有 anyio 预导入警告。未改依赖、TTL 或旧测试。

## 本轮文件与审查范围

以 `modules/ontologymodel` 为根。后端源码目录为 `backend/src/cognitive_platform`。共涉及 20 个文件，含前期已经存在但未纳入 Git 的文件。

| 范围 | 文件 |
|---|---|
| 工作台和装配 | `mapping_workbench.py`、`workbench_rest.py`、`abc_provider.py`、`composition.py`、`a5_publish_enable.py`、`c1_workbench.py` |
| 专业能力 | `domains/a_assets/a5_service.py`、`domains/a_assets/a5_validation.py`、`domains/b_cognition/b1_references.py`、`domains/c_resources/c2_result_ports.py` |
| 测试 | `backend/tests/contract/test_p42_mapping_workbench.py`、`backend/tests/integration/p42_mapping_mysql.py`、`backend/tests/integration/p42_private_ontop.py` |
| 接口 | `contracts/A5_workbench_provider.md` |
| 当前文档目录 | `README.md`、`P4.md`、`P4-2-mysql.md`、`P4-supply-chain.md`、`interfaces.md`、`supply-chain-issues.md` |

对上述文件执行 git diff --check 并逐文件核查 Python 语法、行尾空格和本地文档链接。相对 HEAD 的已跟踪部分为 5 个文件、增加 235 行、删除 32 行，含既有未提交工作。其余 15 个文件未跟踪，不能用 git diff 的行数表示本轮净增量。未提交或推送。

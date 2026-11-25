# ABC-VAL S2/S3 真实 MySQL + Ontop 集成验证报告

执行日期 2026-11-24。业务基线见 [ABC-VAL-01](ABC-VAL-01_scenario_baseline_and_execution_plan.md)，A5 正式修订与可信编排见 [ABC-VAL-02](ABC-VAL-02_d01b_implementation_and_offline_report.md)，授权范围及离线实测见 [ABC-VAL-03](ABC-VAL-03_stage2_execution_report.md)。

## 当前状态

| 核验项 | 状态 | 现场证据 |
| --- | --- | --- |
| 本机预检 | PASSED | 认证确认 MySQL 8.4.11、UUID `f81673cb-c2d0-11f1-a7b7-2ceafc278d1d`、端口 3306、授权 DBA `root@localhost`。非生产属性由项目负责人确认。首轮没有 schema 和账号冲突。 |
| S2-A 真实初始化 | PASSED | 两个专用 schema、9 份迁移和 12 行事实均完成。A5 001→002→003。迁移前的独立哨兵草稿 r1 读回后仍无正式指针。 |
| S2-B 核心真实业务链 | PASSED | 从 B1 确切登记至 BE-08 持久化独立读回。第三次续跑在 A4 的后置检查前已取得完整核心链回执。 |
| S2-B A4 上下文 | PARTIAL | 第四、五次实测 SUMMARY 和 STANDARD 成功。EXECUTION_CONTEXT 触发既有 2 秒观察上限并返回 `UNAVAILABLE`，此次未通过 A4 取得执行证据引用。可选资产关联展示仍为 `UNAVAILABLE`。 |
| S2-C 实际 SQL 下推 | PASSED | 实际 Ontop 八条改写 SQL 验证了两主体的 LIST、两条关系及 COUNT，下推摘要在回执。 |
| S3 真实负例及复跑 | PASSED | 第五次终态 `CHAIN_COMPLETE`。独立 Mapping 的草稿隔离、正式切换、坏候选、撤销、确认失败、事务、范围和证据负例均通过。 |
| 正式 F/D/G 验收 | NOT_RUN | 运行入口仍使用场景专用合成身份、范围、历史审阅/兼容证明、可信意图和审计回执。实际 BE-02 判定、C2 和 BE-08 将通过真实服务执行。 |

## 已执行与可对账证据

- 专用 schema 为 `ecp_abcval_meta` 和 `ecp_abcval_facts`。首轮记录 ID 为 `9be67e33ef284b6dbfed8cdc83f69081`。实际回执为 `.tmp/abc-val-real-dba-01/result.json`，SHA-256 `6ea7e7a46a98a9941fca9d3d3fa72a7dc72851a24a449c36a04ae3cf5679cf98`。
- 首轮迁移为 B1 001、A123 001、A6 001、C1 001、A5 001、C2 001、BE-08 001。第三次 run 新完成 A5 002 和 003。实际回执保留各输入摘要。源 SQL、TTL、三表夹具与全部 9 份迁移共 12 个 SHA-256 全部匹配。
- 11 个本次专用账号均已创建，首轮和第二次回执记录收尾已查询并验证全部账号锁定。第二次续跑实测 11 个账号 `CURRENT_USER()`、无活动角色及准确的 `SHOW GRANTS`，补齐首次登记事务确需的专用 `a3_asset_responsibility_history.INSERT`。A5 002/003 未完成时仅核验已存在的 A5 001 两表权限。
- 本机组件实测 Ontop 5.5.0、Temurin 17.0.20.1、Connector/J 26.10.0。四个端口均通过本机独占 bind 预检。第三次 run 在 `127.0.0.1:18720` 实测回环监听，Ontop `validate` 退出 0，本轮 PID 40412 已停止。CLI、JDBC JAR 及加载工件摘要保存在脱敏回执。
- 进程仅持有临时秘密，本轮回执不保存密码、JDBC 秘密或完整异常文本。既有库、服务和历史账号保持任务前状态。

### 三表事实

独立 MySQL 读取以原始 [合成种子 SQL](../../../scripts/data_setup/mysql/create-database.sql) 抽取的基准逐列比较并检查主外键，三表各 4 行。报告行摘要使用规范 JSON 编码的字符串列投影。以下关系是原始基准，实际语义查询列见后续回执。

| 客户 | 订单 | 成品 | 数量 | 要求/承诺日期 |
| --- | --- | --- | ---: | --- |
| `CUST_VIP_01` | `SO1001` | `FG_A100` | 180 | 2026-04-10 |
| `CUST_KEY_01` | `SO1002` | `FG_A100` | 200 | 2026-04-12 |
| `CUST_STD_01` | `SO1003` | `FG_B200` | 120 | 2026-04-08 |
| `CUST_STD_02` | `SO1004` | `FG_C300` | 90 | 2026-04-14 |

| 独立 MySQL 读回 | 行数 | SHA-256 |
| --- | ---: | --- |
| `customers` | 4 | `69290ea2ed0b89f4e2db9aeced31c188f35fd1b5d06c747e06e27dea3a049ebc` |
| `customer_orders` | 4 | `f45208fe23309d8671b1dc763a0c3acacd782bba6034c4fc0759ddf4a67a66d2` |
| `finished_items` | 4 | `73a67c21e8f95ef11a464b412dc3efcd8c59b869b787ad2a188f76a98f5a33e2` |

实际角色全范围返回四条 `places`、四条 `orders`，等于上表的独立对照。`FG_D400` 未出现在订单边中。VIP 实际得到 `CUST_VIP_01 → SO1001 → FG_A100`，KEY 实际得到 `CUST_KEY_01 → SO1002 → FG_A100`，各自 COUNT = 1。

### 第三次真实主链与 SQL 证据

| 步骤 | 持久状态与确切读回 |
| --- | --- |
| B1、A123、A6 | `abc-val/supply-chain` v1.1.0，B1 包摘要 `333c8911637024e63d5c36f4e29a01f37a42bdb3085dd47d1acb28357677ac76`。资产 `317df48ae9394df19c63688e075ada5e`，A6 生效修订 1。 |
| C1 | `abc-val-source` r1，`abc-customers`、`abc-customer-orders`、`abc-finished-items` 均 r1，经实际 MySQL 列及表类型读取和受限 SELECT 证明结构、可用。 |
| A5、D01-B | `abc-val-chain` r1、generation 1、`PUBLISHED`；操作 `6544948340b7461a9557c417953d320b` 跨连接读回为 `ENABLED`，journal 的 published、finished 为真。 |
| C2、Ontop | C2 r1，摘要 `455b9e2ab4db23ac80ce28735169827b1a1480d81e9d157fc292360f1cd7affd`，独立连接读回当前指针。OBDA `fe1bf811254221705c3868215778c6f93f054ab90a9c44b44b89ce167d8a6f0f`、派生 TTL `381f7268e121f01dbff15e679667ee3c38de92311213b6002d4a63b221a915b4`。 |
| BE-08 | COUNT `[1]`，BE-08 和 C2 的调用 ID 为 `8e3d37679bc04366af80daf891525b1d`。证据由写账号提交，由独立只读账号按 ID 读回 `SUCCEEDED`。范围引用为 `abc-scope.a234897d4e6d471488ef3bc17065fa5a8f2f92457af48701ef523aad933349ee`，结果摘要 `080a9ed428559ef602668b4c00f114f1a11c3f6b02a435f0bdc154578e4d7f22`，证据内配置与上述 C2 r1 一致。 |

Ontop 实际日志中的八条固定请求各有 call ID、scope ref、完整脱敏改写 SQL 和 SQL 字符串的 SHA-256。以下摘取实际谓词。行及关系请求被编译为 SQL 中的选择条件，聚合请求在相同选择条件下执行 SQL COUNT。

| 查询 | VIP SQL 下推位置 | KEY SQL 下推位置 |
| --- | --- | --- |
| LIST | `WHERE 'SO1001' = v1.order_id` | `WHERE 'SO1002' = v1.order_id` |
| places | `WHERE ('SO1001' = v1.order_id AND 'CUST_VIP_01' = v1.customer_id)` | `WHERE ('SO1002' = v1.order_id AND 'CUST_KEY_01' = v1.customer_id)` |
| orders | `WHERE ('SO1001' = v1.order_id AND 'FG_A100' = v1.item_id)` | `WHERE ('SO1002' = v1.order_id AND 'FG_A100' = v1.item_id)` |
| COUNT | `SELECT COUNT(DISTINCT('urn:abc-val:customer-order/SO1001')) ... WHERE 'SO1001' = v1.order_id` | `SELECT COUNT(DISTINCT('urn:abc-val:customer-order/SO1002')) ... WHERE 'SO1002' = v1.order_id` |

第三次 [脱敏回执](../../../.tmp/abc-val-real-dba-03/result.json) SHA-256 为 `1ca0a818cd804fe3009c6aedb639bde7f104dc577617077534fb417611a169e7`。第三次命令为 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.real_run .tmp/abc-val-real-dba-03 --resume-initialization .tmp/abc-val-real-dba-02/result.json`，A4 超时使整体进程退出 2。第三次绑定先核对只读权限，真实 SQL 证明在正式 C2 调用中取得。后续执行器将真实 SQL 的固定形状探测前移到候选范围证明阶段，C2 激活之后再次经过其公开接口核验。

## 实际命令与排障

本机终端使用 `PYTHONPATH=<仓库>/backend/src`、`PYTHON_DOTENV_DISABLED=1`。首轮命令为 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.real_run .tmp/abc-val-real-dba-01 --approved-isolated-run`。脱敏回执为 `FAILED_OR_BLOCKED`，执行器该终态退出 2。无口令握手、CLI `--version`、四端口 bind、摘要及本地脚本自检退出 0；非交互命令在口令输入前明确失败，退出 2。

- 首轮初始化失败后定位一个确定的权限缺口。A123 初次登记在同一事务写 A1、A2、A3 及初始责任历史。原计划只给历史表 SELECT。执行器现补齐这一张专用表的 INSERT。首轮错误已规范化为 `STORAGE_ERROR`，没有原始 MySQL errno。续跑按 C1、B1/A123、A6、A5 哨兵各阶段独立保存脱敏进展。
- 第二次命令为 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.real_run .tmp/abc-val-real-dba-02 --resume-initialization .tmp/abc-val-real-dba-01/result.json`。同一运行代次复核了 12 行数据和权限，继续完成 C1 及 B1/A123，随后 C2 装配抛出 `AttributeError`，由执行器终态映射退出 2。根因为装配用了错误仓储类名，已接到实际 `MySQLRuntimeRepository`。第二次回执 SHA-256 为 `5f38b40a79ceda4cc8bc7c8dd4d40882d8b2207336db78c25c264bff72d3d3df`。
- MySQL 8.4 关闭 `partial_revokes` 时 schema 级 GRANT 会将未转义的下划线视为通配符。执行器根据预检值生成字面 schema 名称，并校验完整授予集合。未改变全局变量。 [MySQL 8.4 GRANT](https://dev.mysql.com/doc/refman/8.4/en/grant.html)
- 当前初始化续跑仅接受来源明确的回执、同一 UUID、精确表集、预期锁定的本次新账号和准确授予。它对已完成业务记录做确切读回，使用同一运行 ID 继续。失败终态保留用于复核。
- 第四次命令为 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.real_run .tmp/abc-val-real-dba-04 --resume-scenario .tmp/abc-val-real-dba-03/result.json`。原配置指针仍为 r1。新 Mapping `abc-val-replay-4bdef33209` 用新操作 `eab667bcad724fca8a12dc17ed341ef7` 再走真实全链，BE-08 新证据 `170ab7c04fd548be850c7490879dfa71` 独立读回。候选先取 10 条真实范围证明，启用后 8 条 C2 公开查询证据再次全部通过。额外候选探测覆盖数量属性。A4 执行观察失败按 PARTIAL 记录，继续 S3。
- 第四次在 S3 的相同依赖候选部署退出 2。两个实测 C2 修订共享内容摘要 `98d7799542f0c2ea3df016d3f79b2a14bfaa312423517efd0779ebd990108f40`，仅按内容摘要创建目录时抛出 `FileExistsError`。隔离工件目录现按摘要与确切配置修订联合命名。第四次 [脱敏回执](../../../.tmp/abc-val-real-dba-04/result.json) SHA-256 为 `798c1b6f3e2d32532d0ab692e5e44b8734a50ec50465f31f2fd84323b590f02c`。
- 本轮最终专项回归实际运行 `.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp $base backend/tests/contract/test_abc_val_scenario.py backend/tests/contract/test_d01b_publish_enable.py`，其中 `$base` 为本轮独立临时目录。退出 0，33 passed in 19.17s。回归用于确认执行器复用的离线装配，真实状态和 SQL 结论均来自真实回执。

新增真实入口 [real_run.py](../../../scripts/poc/abc_val/real_run.py)、[real_database.py](../../../scripts/poc/abc_val/real_database.py)、[real_ontop.py](../../../scripts/poc/abc_val/real_ontop.py)，并补充 [场景 helper](../../../scripts/poc/abc_val/scenario.py) 的确切引用恢复和 [场景测试夹具](../../../backend/tests/fixtures/abc_val.py) 的可复用上下文快照入口。A/B/C 领域服务和 D/G 源码保持本轮前版本。

### 第五次续跑结果

实际命令为 `.\.venv\Scripts\python.exe -B -m scripts.poc.abc_val.real_run .tmp/abc-val-real-dba-05 --resume-scenario .tmp/abc-val-real-dba-04/result.json`。终态 `CHAIN_COMPLETE`，全部 11 个本轮账号已锁定、没有收尾错误，按执行器退出条件为 0。[最终脱敏回执](../../../.tmp/abc-val-real-dba-05/result.json) SHA-256 为 `e9454611d0152eab372399c16bfd012f76d6d0077a01e294af0b0bce0aa323af`。

本次只读保留上轮指针 `abc-val-replay-4bdef33209` r1、旧证据 `170ab7c04fd548be850c7490879dfa71` 并跨会话重新核对。新运行 `e061711db5b54fa384e90b2ec2fc5a43` 的 Demo Mapping 为 `abc-val-replay-e061711db5`，操作 `de716d88852f4304b00c390a3a4f5614` 读回为 ENABLED，当前 C2 r1 摘要 `7b13096292148c3dd51a0a65f59cf37963bd5d95e91389f1abf3c6d551c673d6`。BE-08 实际 COUNT [1]、独立读回为 SUCCEEDED，调用与证据同 ID `b6850e5dc04b46d3969494217bab4f91`，范围引用 `abc-scope.14503dd689f1d3ef4031101b48b9f0d2250d715dbacaf903ffa71179820f7dd6`。双方各四条 C2 查询及八条实际 SQL 范围通过，再现独立事实对照。

| 真实负例 | 实际观察 |
| --- | --- |
| 草稿隔离 | 独立 Mapping 上保存 r2 后，正式 r1 与 C2 COUNT [1] 继续可用。仅验证同依赖候选未改变指针。 |
| 无效确认 | 已验证候选仍需可信确认。伪确认返回 `AuthorizationDenied`，未激活。 |
| 相同依赖坏候选 | 私有 Ontop CLI 对坏工件退出 1，仍可查询原有效配置。 |
| 正式变化与撤销 | r2 正式发布后、激活前，旧配置和准备中的候选均返回 `CONFIG_NOT_ACTIVE`。新候选重新验证、显式激活后旧配置仍拒绝。正式撤销后新配置返回 `MAPPING_UNAVAILABLE`。 |
| 失败终态和对账 | 操作 `dae5dc0b1d9f44ada3063c31878d7ceb` 是 `PUBLISHED_NOT_ENABLED`，真实 Ontop 失败原因 `ONTOP_VALIDATION_FAILED`。原操作 ID 重入只读回，没有再次生成候选或发布。 |
| MySQL 并发与回滚 | 两条应用连接竞争预计代次，结果为一个 `PUBLISHED`、一个 `WRITE_CONFLICT`，独立读回 generation 1。无有效 journal 的事务回滚，独立连接看不到正式指针。 |
| 数据范围 | VIP 指定 SO1002 返回 `SCOPE_UNENFORCEABLE`。受权但无匹配关系返回成功空集。真实端点返回后撤销范围，结果被拒，持久 DENIED 证据 `57fe8994cadb469db7f80225b64ef12f` 无结果摘要。 |
| 证据写入失败 | 对只读证据账号的真实写入尝试失败。返回 `EVIDENCE_UNAVAILABLE`，按调用 ID `396a3cde9b8c448a80a7d2ba9c520686` 独立查询无成功记录。 |
| 保留 Demo | 状态变化负例始终使用各自 Mapping。完成负例后复跑 Demo 查询仍返回 VIP 的 SO1001→FG_A100。 |

候选范围证明绑定已核验版本、独立 JDBC 账号和真实 SQL 摘要，覆盖 VIP/KEY 两身份的列表、数量属性、两条关系和 COUNT。四个通过验证且启动的回环端点用端口 18720–18723，均只停止本轮进程。注入坏工件的两次 CLI 各退出 1，未启动额外端点。两个 schema、正式状态、工件和脱敏证据保留。11 个本轮账号锁定并读回。历史账号和其他库保持原状。

已完成回执可作为 `--resume-scenario` 的新一轮起点。续跑仍须核对目标实例、对象、授权和工件，并经已获准的本机遮蔽渠道开启本轮专用账号。执行器保留原配置，给新的运行 ID 建立独立 Mapping 及可信操作。恢复既有持久配置的实时服务还需按 C2 契约重新核验部署实例和范围绑定。已有指针可用于对账。

## 后续演示与 API 准入

真实 A/B/C 查询与证据核心已经达到技术验收。包含 A4 授权执行证据引用的完整链为 PARTIAL，后续还需解决现有观察时限内的多次真实读取，并验证 Demo 启动后确切 C2 部署绑定。配置、两条查询和 BE-08 持久证据已有轻量 API 的后端基础。A4 执行证据面板仍有上述准备工作。封闭合成场景继续使用 G1 合成身份、范围及审阅和兼容性证明，G2 场景回执，以及 F/D 受控调用适配。正式身份、审计和 D 生产链由对应模块另验。本轮在真实验证后停止。

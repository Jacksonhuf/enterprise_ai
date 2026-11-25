# ABC-VAL 第二阶段综合执行报告

核验日期 2026-11-24。工作区基线为 `master` 的 `6cb8a7e90a7aef839b94361312322dcb0b4298ec` 及任务开始时已有的 BE-09/10、D01-A/B 未提交成果。业务预期来自 [ABC-VAL-01](ABC-VAL-01_scenario_baseline_and_execution_plan.md)，正式修订和编排边界沿用 [ABC-VAL-02](ABC-VAL-02_d01b_implementation_and_offline_report.md)。下文区分本轮实测、隔离替身和申请中的真实环境操作。

## 一、阶段结论

| 范围 | 当前状态 | 证据或条件 |
| --- | --- | --- |
| S1 核心业务链 | PASSED | B1 确切 TTL → A1/A2/A3 → A6 → C1 → A5 正式修订 → D01-B → C2 → 两条单跳查询 → BE-08 服务消费及授权读回 → A4。专项 13 项、受影响回归 181 项、全量 unit/contract 458 项通过。 |
| A4 可选关联展示 | PARTIAL | DISCOVER、SUMMARY、STANDARD 与适用的 EXECUTION_CONTEXT 已实测。STANDARD 的资产级关联投影为 `UNAVAILABLE`，场景未接入这项展示。 |
| S2 真实隔离 MySQL + Ontop | BLOCKED | 已准备统一申请。批准、非生产实例身份确认及安全凭据交付待负责人处理。本轮未连接、未执行 DDL/DML、未启动 Ontop。 |
| S3 真实异常和复跑 | NOT_RUN | 等待 S2 主链和共享授权。 |
| 正式 D/G 联合验收 | NOT_RUN | S1 使用专用受信装配。S2/S3申请继续使用相同的合成角色与可替换权限/审计测试适配。 |

## 二、业务输入、独立预期和观测

原始 [三表种子](../../../scripts/data_setup/mysql/create-database.sql) 和 [B1 供应链 TTL](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl) 保持原样。专用 [fixture.sql](../../../scripts/poc/abc_val/fixture.sql) 精确投影每表四行，共 12 行。隔离投影显式声明业务键与引用约束。测试先从原始 SQL 独立抽取三条 INSERT 并加载到另一内存库，逐字段比对 12 行与源摘要，再以独立预期断言两条语义查询。未增加基准事实行。

| 客户键 | 订单键 | 成品键 | 数量 | 要求/承诺日期 |
| --- | --- | --- | ---: | --- |
| `CUST_VIP_01` | `SO1001` | `FG_A100` | 180 | 2026-04-10 |
| `CUST_KEY_01` | `SO1002` | `FG_A100` | 200 | 2026-04-12 |
| `CUST_STD_01` | `SO1003` | `FG_B200` | 120 | 2026-04-08 |
| `CUST_STD_02` | `SO1004` | `FG_C300` | 90 | 2026-04-14 |

类和谓词取自原始 TTL 命名空间 `urn:enterprise-cognitive-platform:supply-chain#`。实例使用阶段一规定的 `urn:abc-val:customer/{customer_id}`、`urn:abc-val:customer-order/{order_id}`、`urn:abc-val:finished-item/{item_id}`。离线实测以下结果。

- 全范围主体分别得到四条 `places` 和四条 `orders`。客户、订单、成品各自的类计数均为 4。`FG_D400` 存在于成品类中，未出现在 `orders` 结果中。
- VIP 仅得到 `CUST_VIP_01 → SO1001 → FG_A100`。KEY 仅得到 `CUST_KEY_01 → SO1002 → FG_A100`。VIP 指定 KEY 的订单主体被拒绝。缩小关系目标范围后结果为空。适配测试记录了 C2 生成的、同时约束主体与目标的 SPARQL。真实 Ontop 是否把这些约束下推到实际 SQL 仍待 S2/S3 验证。
- BE-08 的固定查询是 VIP 可访问订单的计数，独立预期为 1。BE-08 消费实际 C2 单行 `xsd:integer` 结果，校验前后授权与完整依赖，再写入自己的证据。A4 用同一资产和依赖读回受权证据引用。KEY 查询同一资产时看不到 VIP 的证据 ID。

## 三、执行顺序与权威边界

| 顺序 | 实际调用与关联 | 实现和本轮替身 |
| --- | --- | --- |
| 1. B1 | 注册 `abc-val/supply-chain`，导入 v1.1.0 确切包，登记审阅，读回包、成员原始字节和 SHA-256。 | 真实 B1 Application Service 和 RDF 解析。B1 仓储采用内存。 |
| 2. A1/A2/A3 → A6 | `register_asset`、按专业引用和资产 ID 读回资产、元数据与责任。绑定此次生成的资产 ID 后通过 `activate` 生效，并读回 A6 修订。 | 真实 A1/A2/A3、A6 与公开 B1 验证边界。各仓储采用内存。 |
| 3. C1 | `register_source`、`register_resource`。核对 source/resource ID、两个 revision、位置和 TABLE 类型。结构及可用性证明绑定确切 C1 读回。 | 真实 C1 Application Service。内存仓储。窄证明 Port 使用夹具声明的列和可用性，未做真实数据库探测。 |
| 4. A5 | 从 B1 锚、三个 C1 引用构建 Mapping。先保存草稿，再经 D01-B 启动确切修订的发布。 | 真实 A5 Application Service 与 D01-A 正式修订、操作记录语义。内存仓储。 |
| 5. D01-B → C2 | 一个可信合成意图绑定操作 ID、Mapping 修订和摘要、预期正式版本及 C2 指针。发布后准备并验证候选，随后签发绑定候选的可信确认，显式激活并读回。 | 真实 D01-B 和 C2 Application Service、依赖检查、工件编译、指针控制。C2 内存仓储。部署 Port 按配置和工件摘要绑定测试端点。G2 适配对真实 C2 事件生成并验证测试回执。 |
| 6. C2 应用查询 | 两次 `execute_semantic_query`，一条 `places`、一条 `orders`。查询同时绑定启用的确切配置和数据范围。 | 真实 C2 受控查询入口、SPARQL 编译及 HTTP 客户端。替身端点用 SQLite 执行生成的 OBDA SQL（仅将 `CAST AS BINARY` 转为 `CAST AS BLOB`），据实际行构造 RDF，并用 RDFLib 求值实际 SPARQL。 |
| 7. BE-08 | `C2CountQueries` 通过 `get_runtime_status` 和 `execute_semantic_query` 消费单个批准的 COUNT。BE-08 的调用 ID 透传 C2，结果配置、范围引用和 ID 一致后生成证据。`EvidenceReader.read` 先检查授权，再核对确切依赖。 | 真实 BE-08 服务、C2 适配、证据投影与受权读回。闭环用内存证据仓储。MySQL 证据适配仅用连接替身证明提交和独立连接读回契约。 |
| 8. A4 | 按同一资产走 DISCOVER、SUMMARY、STANDARD 和 EXECUTION_CONTEXT。执行上下文搭配 BE-08 当前依赖和确切受权证据。 | 真实 A4 Application Service。读侧适配通过公开接口获取资产、专业模型、生命周期和执行证据。兼容性证明和证据 ID 关联由本场景夹具显式登记。 |

F 只负责固定业务操作和可信意图入口。D 使用测试侧受控调用对象和现有公开契约。G1 适配提供合成双身份、确切授权项和每行范围，权限判定调用实际 BE-02；范围随请求重新检查。G2 回执和来源校验只适用于本场景真实 C2 事件。端点响应由数据计算。所有替身只由 [ABC-VAL 测试装配](../../../backend/tests/fixtures/abc_val.py) 接入。

一次独立只读账本采样得到订单计数 `[1]`，证据调用 ID `68bd50a6abd140899e60731b9192003e`。同次 B1 包摘要为 `333c8911637024e63d5c36f4e29a01f37a42bdb3085dd47d1acb28357677ac76`，C2 配置为 `abc-val-chain` r1，摘要 `eeebe155fed5e82993554d47b7a707e56a264df5d9a39d224f6de20681a47bb2`，结果摘要 `080a9ed428559ef602668b4c00f114f1a11c3f6b02a435f0bdc154578e4d7f22`。一次运行的资产、操作、调用等 ID 随执行生成。以上摘要仅用于对账该离线样本。

## 四、异常、排障和回归

| 验证项 | 实测 |
| --- | --- |
| A5 草稿隔离、静态校验和 C2 候选验证 | r1 继续可用。r2 草稿保存、静态校验和单独 C2 候选验证均不改变当前指针。可信任务发布 r2 后，旧配置不可消费。 |
| 失败确认与操作重试 | 伪造意图不发布。发布成功但验证失败返回 `PUBLISHED_NOT_ENABLED`，旧正式依赖已经失效。相同操作 ID 重试仅对账。D01-B 受影响回归覆盖错绑、过期、重放和提交不明。 |
| 同依赖坏候选 | 无法验证的候选保留同正式依赖下当前可用配置。 |
| 撤销和范围 | 正式撤销后旧配置拒绝消费。缺任一身份、越出订单主体或请求契约范围被拒。执行中的范围撤销使结果不可交付，失败证据没有结果摘要。 |
| C2 关联和 BE-08 证据 | 回执调用 ID 或范围不匹配即失败。证据写入失败不会重新执行查询或返回成功。授权读回核对快照，另一个主体无法读回。 |

自主排障实际复现两处失败。第一处是 C1 凭据引用 `env:ABC_VAL_TEST_ONLY` 触发 `INVALID_INPUT`，修正为符合公开格式的非秘密符号 `ABC_VAL_TEST_ONLY`。第二处是未提前绑定新资产 ID 导致 A6 `AUTHORIZATION_DENIED`，将 B1/A1 登记和 A6 生效之间的授权显式绑定给该资产。两处按现有校验修正装配；初次正常链两次退出 1，修复后退出 0（1 项通过）。未改业务断言或权限判定。

### 可复跑入口及实际命令

在仓库根目录运行。实际使用 Windows PowerShell、已有 Python 3.13.8、SQLite 3.50.4、RDFLib 7.6.0。前三条 `--basetemp` 使用各次独立目录，重跑时更换尾部或生成新 GUID。测试入口仅指定 unit/contract 或其子集。

```powershell
$env:PYTHONPATH=(Resolve-Path ./backend/src).Path
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:PYTEST_PLUGINS=''

& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp 'C:/enterprise-cognitive-platform/.tmp/abc-val-s1-final-9c06030b2d644fdda10a2d207b3ddf58' backend/tests/contract/test_abc_val_scenario.py

& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp 'C:/enterprise-cognitive-platform/.tmp/abc-val-s1-affected-1fa089bfabf1417bacc4bd8d25aa917c' backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_be10_c2_contract.py backend/tests/contract/test_d01b_publish_enable.py backend/tests/contract/test_be09_a4_contract.py

$testRoot=Join-Path (Resolve-Path -LiteralPath .tmp).Path "abc-val-s1-full-$([guid]::NewGuid().ToString('N'))"
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp $testRoot backend/tests/unit backend/tests/contract
```

| 运行 | 退出码 | 实际结果 |
| --- | ---: | --- |
| 正常链排障，专项命令加 `-k business_chain --tb=short` | 1 / 1 / 0 | C1 INVALID_INPUT、A6 AUTHORIZATION_DENIED、修复后 1 passed |
| S1 专项 | 0 | 13 passed in 8.27s |
| 受影响回归 | 0 | 181 passed, 1 warning in 9.59s |
| 完整 unit/contract | 0 | 458 passed, 1 warning in 18.60s，实际临时目录后缀为 `a343b8ab5c4c405d9ac921a6686457bb` |
| 独立证据采样 | 0 | 同次调用、配置、授权范围、结果摘要和证据读回已核对 |

Starlette 在现有 TestClient 导入处报告 httpx 弃用警告，测试成功。独立证据采样使用同一环境，运行 `./.venv/Scripts/python.exe -B -`，从标准输入调用 `bootstrap_facts`、`Scenario.publish(scenario.first_draft, 0)`、`Scenario.approve_count`、`be08.execute` 和 `reader.read`。

### 本轮文件变更

| 文件 | 用途 |
| --- | --- |
| [be08_integration.py](../../../backend/src/cognitive_platform/be08_integration.py) | 给授权、执行、证据传递同一调用 ID，提供当前依赖只读入口，成功证据记录范围引用。 |
| [be08_c2.py](../../../backend/src/cognitive_platform/be08_c2.py) | 绑定受控 COUNT，消费真实 C2 结果，校验确切配置、调用及授权范围。 |
| [be08_evidence.py](../../../backend/src/cognitive_platform/be08_evidence.py) | 投影证据；以现有 BE-08 表持久化与独立读回；对读回执行授权及依赖核对。 |
| [BE-08 契约](../../../contracts/BE-08_abc_integration_version_consumption_contract.md) | 同步公开受控查询、证据读回与 A4 消费约束。 |
| [ABC-VAL 场景装配](../../../backend/tests/fixtures/abc_val.py)、[专项测试](../../../backend/tests/contract/test_abc_val_scenario.py) | 隔离装配、原始数据比对、可复跑主路径和负例。 |
| [fixture.sql](../../../scripts/poc/abc_val/fixture.sql)、[scenario.py](../../../scripts/poc/abc_val/scenario.py) | 供后续复用的三表数据投影、公共注册和 Mapping 构造。 |
| [BE-08 unit](../../../backend/tests/unit/test_be08_integration.py)、[BE-08 contract](../../../backend/tests/contract/test_be08_integration_contract.py)、[C2 unit 夹具](../../../backend/tests/unit/test_be10_c2_runtime.py) | 更新测试 Port 签名，允许场景复用可指定 RuntimeKey 的内存仓储夹具。 |
| 本报告 | 综合实测与 S2/S3 统一申请。 |

## 五、S2/S3 隔离真实环境统一申请（待明确批准）

申请范围是同一隔离场景的预检、建库授权、显式迁移、装入合成数据、真实组件运行、负例、受控复跑及收尾。以下目标为历史候选。批准前需要确认非生产身份，使用本地受保护渠道交付访问。此处尚无真实执行结果。

### 目标实例和最小权限

- 候选 MySQL `127.0.0.1:3306`，历史 8.4.11，历史实例 UUID `f81673cb-c2d0-11f1-a7b7-2ceafc278d1d`。来源为 [BE-10 历史专项申请](../reports/BE-10_special_gate_request_20261123.md)。获批后先用负责人允许的现有管理连接读取 `@@server_uuid`、`@@version`、`@@port`、`CURRENT_USER()`，通过权限元数据确认所有新 schema 和账号无冲突，核对监听仅限批准的本机环境。预检时不开业务表。身份、版本、端口、schema 或账号冲突时停止对应操作。
- 新建 `ecp_abcval_meta` 和 `ecp_abcval_facts`。所有测试账号限定 `@127.0.0.1`。使用负责人确认的本地安全凭据注入，或授权管理员协作执行 admin 步骤。凭据不进入对话、命令行参数、仓库或报告。
- 候选 Ontop `C:/ontop` 已有 5.5.0、Connector/J 26.10.0、Java Temurin 17.0.20.1。S2 预检读取实际可执行版本和本地包摘要。私有候选端口 `127.0.0.1:18720–18723`，供 r1、r2、坏候选及一次复跑。只启停本轮 PID。启动前要求已存在的本机隔离约束，启动后核对实际监听和工件。若无法保证隔离，停止并另行请示。

| 新账号 | 权限申请 |
| --- | --- |
| `abcval_migrate` | 两个专用 schema 上的 CREATE、REFERENCES，用于下表显式迁移和事实表结构。由授权管理员创建 schema、账号、授予表级权限并收尾锁定账号。 |
| `abcval_seed` | 仅三张事实表 INSERT。 |
| `abcval_b1` | B1 七表 SELECT；允许 INSERT model/version/member/entity/review/reference；行锁所需 UPDATE 仅 model.label、version.graph_metadata。 |
| `abcval_a123` | A1/A2/A3 四张自有表 SELECT；A1 资产、A2 元数据和 A3 责任表 INSERT，用于初次登记。 |
| `abcval_a6` | 生命周期事件表 SELECT、INSERT。 |
| `abcval_c1` | C1 三表 SELECT，source/resource 表 INSERT。结构证明单独用有权账号读取三张指定表的 `information_schema` 列和键、表类型等元数据。 |
| `abcval_a5` | A5 四表 SELECT、INSERT。UPDATE 列仅 mapping.current_revision、mapping_formal 的 revision/generation/status、publish_operation 的 published/finished/failure_code。 |
| `abcval_c2` | C2 两表 SELECT、INSERT，UPDATE 列仅 slot 的 asset_id/current_revision/last_revision 与 config.runtime_status。 |
| `abcval_be08` | 证据表 INSERT。 |
| `abcval_readback` | 三张事实表 SELECT，及批准清单内 B1、A1/A2/A3、A6、C1、A5、C2、BE-08 自有表 SELECT，用于操作方独立核验。业务应用服务仍通过各自公开接口协作。 |
| `abcval_ontop` | 仅三张事实表 SELECT，核验授权元数据、实际生效权限和 SQL 数据范围。 |

### 输入及摘要清单

只在空 schema 进行初始化。以下均为本轮从文件重算的 SHA-256。真实环境运行前复算一遍，差异先对账。按每模块序号执行显式迁移，A5 顺序必须为 001→002→003。

| 路径 | SHA-256 |
| --- | --- |
| `scripts/migrations/b1/001_create_b1_semantic_assets.sql` | `776fbbeee7c26dafdda888d677ffceb68d5b8b94865236b23b405a7c57cfaf74` |
| `scripts/migrations/a1_a2_a3/001_create_a123_assets.sql` | `217f995fa4bbc17751a0a7bda5c618f0cfdca6bc8f08da8d1608b53e95da4d86` |
| `scripts/migrations/a6/001_create_a6_lifecycle.sql` | `ab29f995164ba99023d83e1dd457c396d2ba6545dc467d248199d08d5edc37f8` |
| `scripts/migrations/c1/001_create_c1_metadata.sql` | `3aad28b469a3f8083f0faffa3453234c19e433b4c2489e1ec97ee04e14afefcc` |
| `scripts/migrations/a5/001_create_a5_mapping.sql` | `206bf2fb9902a9864ee6e250de5d3b883b4349955725c724819ecd6ff42615c2` |
| `scripts/migrations/a5/002_add_a5_release.sql` | `9188756a89b7875286ab821b2209d9bb25ac55167a5043d5184ca2bcee6e48e7` |
| `scripts/migrations/a5/003_add_a5_publish_operation.sql` | `615285382014c312247c58e6ff23f56ecba6e8ab7fa970743967e382be9fae36` |
| `scripts/migrations/c2/001_create_c2_runtime.sql` | `eb50657ecd998571e9ece1a0f946a600b2fbd2f0ff4cd0df7ce3bb2d8aada057` |
| `scripts/migrations/be08/001_create_be08_runtime_evidence.sql` | `7dc84799ff1962dcc19051d6f55c59e880a2ca5b0bfd4d3b91046e8597577ecb` |
| `scripts/poc/abc_val/fixture.sql` | `721117f75bf6bf1949876ab398798ece4fe9972bf753ddd4d04e3b954c68aec8` |
| `scripts/data_setup/mysql/create-database.sql`，只读比对源 | `8cc1c199aa6c6bd6662d68dd9183df96ce79bc75d2ca83a01a5cd403e5888c7e` |
| `backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl` | `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3` |

真实 OBDA/TTL 工件含运行时确切依赖和库名，摘要在 S2 生成并记录。先从真实 C2 服务导出和独立复算，再将确切 RuntimeKey/config revision/digest、工件摘要、核验后的 endpoint/PID 绑定给部署 Port；候选与已激活状态均做独立读回。JDBC properties 保留在专用受限临时目录，通过安全方式提供，结束按本次范围处置。

### 获批后执行和证据

1. **预检和初始化。** 核对实例及命名空间后的迁移由明确选定的连接执行。计划在 A5 001 后用独立哨兵 Mapping 保存一份草稿，随后执行 002/003，复核已有草稿未变成正式修订。种子只加载一次。提交后独立连接查库、三表键/列、行数及内容摘要。每一步记录版本、退出码和许可身份，遇到部分 DDL 已提交时先核对实际对象。
2. **真实持久化主链。** 复用场景注册和 Mapping helper，装配 B1、A1/A6、C1、A5、C2 的真实 MySQL 仓储。C1 通过公开引用核对确切来源和资源修订，绑定对批准三表的只读结构/可用性证明。运行 D01-B 的合成可信意图。真实 Ontop 工件加载前校验端点隔离、版本和摘要，执行真实两条关系查询。通过新连接读回 B1 包、A6 生效、A5 正式修订/操作、C2 候选/当前指针和 BE-08 证据。
3. **并发和事务。** 两条独立 A5 连接对同一预期代数竞争正式选择，确认只有一次成功及正式代数和操作记录一致。并测首次发布和同代数冲突、失败事务写入的可见性、同一操作 ID 恢复对账，以及 C2 指针并发和断开后跨连接读回。隔离竞争使用单独测试操作或哨兵，保留主场景已确认预期。
4. **实际 SQL 范围。** 取证申请仅限本次 Ontop 进程的隔离诊断（如该版本支持的 `ontop.queryLogging.includeSparqlQuery` 和 `ontop.queryLogging.includeReformulatedQuery`）。对被批准的固定查询保留脱敏的 SQL 模板和相关摘要。核对 VIP/KEY 针对共享成品的主体与目标谓词进入数据访问范围、聚合 SQL 在计数前已受限；同时对照独立只读事实查询和实际结果。如果日志仍不足以证明实际执行范围，标记 BLOCKED，另行提交有限的观测方案。此申请不涵盖 MySQL 全局日志、全局配置或防火墙修改。
5. **S3 异常与复跑。** 运行 r2 草稿隔离与正式切换、无效确认、真实 `PUBLISHED_NOT_ENABLED` 对账、同依赖坏候选、权限和正式漂移/撤销/过期，以及证据与实际结果关联。允许同一隔离环境重复查询和读回。需要产生新记录的复跑使用新场景运行 ID 或明确的新用户意图及确切修订。失败操作原 ID 仍只做对账。若无单独启用入口，保留已发布未启用终态，待负责人授权新操作；不回切旧依赖。
6. **停止和保留。** 在身份/权限/摘要不符、事务结果不明、实际 SQL 超范围或证据不一致时停止对应路径。记录最近确认的 generation、指针、回执、PID 和待对账项；保持失败终态可读。只关闭本轮启动的实例、清除本轮运行生成的临时凭据材料，由负责人锁定本轮测试账号，保留两个 schema 和无秘密证据。后续重复测试可复用该隔离基线。既存历史账号保持锁定。重新启用测试账号或破坏性重置（DROP/TRUNCATE/覆盖已有数据）需另行明确授权。

### 负责人最小输入

1. 确认上述 UUID 对应非生产实例，批准两套专用 schema、表级账号、四个本机端口及列出的操作；或提供替代环境的核验信息。
2. 指定现有安全凭据交付渠道及执行 DBA 步骤的负责人。确认现有 Ontop/JDK/JDBC 路径、局部 SQL 诊断和收尾锁定范围。
3. 确认在保持合成主体、数据与 G1/G2 专用适配的条件下允许继续 S2/S3 技术验证。若需要额外的启用恢复动作或生产级权限接入，由主管先确定权限和接口语义。

## 六、第三阶段实际准入

目前可复用专用装配和业务夹具编排离线验证。面向 Demo 的配置端需要真实发布操作读回和 C2 指针，查询端需要真实隔离 Ontop 的受控范围证据，证据面板需要 BE-08 独立持久化读回，以及按 A4 授权裁剪。同一确切依赖链在 S2/S3 有记录后再进入第三阶段。正式 D/G 联合验收独立记录。本轮停在 S2 真实环境授权门禁。

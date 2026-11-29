# BE-11 V1.1 执行报告

2026-11-28，北京时间。任务依据为 [BE-11 V1.1](../BE-11_cognitive_asset_foundation_and_b1_b2_enhancement_v1.1.md)。BE11-D01—D09 仍为 `CONFIRMED`，本方实现与跨团队候选接口的状态详见 [设计变更](../BE-11_cognitive_asset_design_changes.md) 和 [实际合同](../../../contracts/BE-11_cognitive_asset_contract.md)。

## S0 仓库、权威与执行范围

起点分支 `master`，HEAD `2b518ec`，与 `origin/master` 状态同步。起点已有一份未跟踪的 V1.1 任务书，作为本轮权威输入保留。仓库内未找到历史 BE-11 V1.0 正文或报告，也未找到 TTL 提及的独立《供应链本体模型设计详细说明.md》。样板字段由原始 TTL 和实际种子表确认。

| 处置 | 模块及现场事实 | 权威、依赖与受影响验收 |
|---|---|---|
| KEEP | BE-01 FastAPI、配置、日志、MySQL 基础连接。BE-02 `AccessControl.authorize` 按可信 Provider 的用户与应用/Agent 准入。 | 基础连接为本地 MySQL，G1 模块只有公开边界和基础授权器。B2/A5/A4 复用默认拒绝。AC-04/06/08/09。 |
| ADAPT | BE-03 `B1Service` 具备模型、原 TTL、版本、索引、标注及包审核。 | 原包为结构权威。新增确切摘要的索引读取与标注有效修订接缝。现有包级审核缺少标注绑定。AC-01/05/06。 |
| KEEP / DEFER | BE-04 C1 `get_resource` 可读取有权资源和元数据修订。ABC-VAL 工作台另有范围受控的场景接线。 | C1 继续持有资源及修订。当前 A4 核心未装配 C1 正式资源消费，仍需实际有效性证据。AC-06/09。 |
| ADAPT | BE-05 A5 Mapping Revision 及发布操作已实现。其内嵌 Association 属 Mapping 的 C1 资源关联。 | A5 专有普通资产关系另表，复用 C1/B1 与 G1 公开边界，Mapping 权威及版本不变。AC-05/09。 |
| ADAPT | BE-06 A1/A2/A3 的 `ProfessionalSources` 原支持 B1/C1/A5，目前新增 B2 类型。 | A1 稳定幂等登记，A2 通用分类，A3 可信 Owner。新 CHECK 保留历史三类约束。AC-04。 |
| ADAPT | BE-07 A6 `LifecycleService` 通用核心已有单一当前事件与授权兼容检查，B1 有原审核适配。 | 通过组合适配扩充 B2。激活与 D 执行兼容各有证明。专业审核生产提供方仍缺。AC-04/07。 |
| KEEP | BE-08 证据及 A4 只读执行依赖已存在，ABC-VAL 有独立真实 MySQL/Ontop 项目级取证。 | 真实 D/F/G 当时仍为场景替身。保留旧 B1 读取，B2 返回 NOT_READY。AC-06/07/09。 |
| ADAPT | BE-09 `discover` 和三层 `get_context` 实际默认 B1。 | BE-11 可选 B2 装配与内部供给；C1 分支待有效性接线。先过滤权限，复核输出。AC-06/09。 |
| KEEP | BE-10 C2 QueryProvider 的 Query 为 LIST/COUNT、单类加单字段或一条边、主体及目标 IRI 约束。 | 保留 C2 派生 Ontop 权威。全量 OTD/规则的 D2/C2 差距记录于合同。AC-07/09。 |
| ADD | B2.1—B2.3 专业写入、版本、公共读取、表达校验、DEMO 专业定义。仓库未见可复用的同口径 B2 样板。 | B2 自有表和写入服务，A 经公开服务读取。AC-02/03/04/06/07/08。 |
| DEFER | D/E/F 代码与实际联调环境缺失，G 仅有局部公开边界，工程参考提供候选 D-API/B2D/G-SEC 与明确五类能力。 | 本方推进开发、真库和组件探测。真实 D2/G1/E/F 联调保持 BLOCKED/NOT_RUN。 |

历史交付证据沿用原范围。BE-01—03 的基础与 B1 验证、BE-04/05 的隔离组件验证、BE-06 A1/A2/A3 隔离环境、BE-07 A6 离线、BE-08 隔离证据、BE-09 离线 A4、BE-10 C2 与 ABC-VAL 的场景实证分别见 [历史报告目录](.) 和 [ABC-VAL 真组件报告](../validation/ABC-VAL-04_s2_s3_real_integration_report.md)。

S0 将工作限制在本方 A/B 服务、C2 编译器的只读复用、增量迁移、专项测试/夹具及三份报告材料。S1 验收 B1 确切内容及扩展供给，S2 验收 B2 版本和静态校验，S3 验收 A1—A6 适配及旧行为，S4 运行样板、真库、Ontop 与 BE-01—10 受影响回归。

## S1—S4 实际交付

- S1 实现统一可扩展内容段，B1 以包摘要与 IRI 定位 Class、Property、具名关系。标签、说明及有效标注修订分别保留来源。索引读取无权、正式生命周期无效或未接生产标注证明时按已核验条件拒绝或裁剪。
- S2 实现 B2 内部创建、编辑、列表、术语搜索、冲突提示、详情和历史读取。单调版本追加、乐观条件确认、审核与执行就绪分离。静态类型、关系、日期、输入和操作符校验通过只代表 `STATIC_PASSED`。
- S3 实现显式 B2 登记、A5 普通关联及 A6 证据适配，A4 保留 BE-09 的旧版 B1 形状并可接入 B2 供给。新增投影上限采用 5 秒专用观测预算，BE-09 原查询使用原有 2 秒预算。本方采用按需供给，管理员与前端继续使用既有权限和字段来源。C1/C2、BE-08 兼容契约通过既有调用复用。
- S4 样板与预期见 [运行夹具](../../../scripts/poc/be11/README.md)。复用 ABC-VAL 已验证的原 TTL 导入，以及既有 MySQL `customers`、`customer_orders`、`atp_commitments` 三张种子表。保留 4 个客户、4 条订单、2 条历史承诺，在隔离库内补齐 1 条订单及 5 条承诺。新建 2 个术语、1 个指标、1 个规则，使用 DEMO 专业版本与可重跑公开服务。原 TTL、历史样板、业务源和 Mapping 未追加写入。

## 数据库操作及组件记录

使用现有应用配置加载器在程序内认证，工具批准后接入本机回环。主机 UUID 与已确认本机开发环境一致，脱敏标识为 `6b9d0cbbf615f955`，MySQL 为 8.4.11。运行前验证目标 schema 与账号名称无冲突，显式在每轮全新的隔离 schema 上应用 B1/A1/A6 基础迁移和 BE-11 三份迁移。三份增量分别为 `a1_a2_a3/002_allow_b2_binding.sql`、`b2/001_create_b2_definitions.sql`、`a5/004_create_a5_ordinary_association.sql`。模拟业务事实置于另一逻辑库。角色按 B1、B2、A1–3、A5、A6 和事实读权限分离，真实权限负测覆盖跨域私表访问和事实写拒绝。

临时账号口令由进程生成，使用数据库驱动和短生命周期环境传递。Ontop 使用只读账号和根目录临时路径，结束时移除临时工件。测试过程中不使用生产 Runtime。数据库 DDL 边界以每轮新 schema 隔离，DML 事务验证回滚。每轮结束验证锁定本次 6 个账号，保留隔离库供复核。

| 轮次 | 隔离 schema 后缀 | 结果 |
|---|---|---|
| 1 | `f0704bd9_meta`、`f0704bd9_facts` | 迁移全部成功。隔离测试 2 通过、1 失败，A4 投影多依赖复核超时。未运行 Ontop。 |
| 2 | `9efec54b_meta`、`9efec54b_facts` | 3 通过、1 失败，A4 投影超时。Ontop 5.5.0 返回允许的 1 条订单→客户关系，退出 0。 |
| 3 | `0cdba636_meta`、`0cdba636_facts` | 3 通过、1 失败，A4 投影超时。Ontop 复测通过。 |
| 4 | `b3c58aa8_meta`、`b3c58aa8_facts` | 最终代码迁移成功，4 通过、0 失败、0 跳过。Ontop 返回允许的 1 条关系，退出 0。六个测试账号均已锁定。 |

最终轮表读回为 4 个客户、5 条订单、7 条承诺。迁移 SHA-256 由执行入口逐份输出。A1/B2/A5 三份增量分别为 `58c8846027b41ddfd80e73dcbe5740de24e14e65adaa4fe735d395f4c08b51c1`、`fd488718b854cb0bd3cc907988876593b3df3be047837b48ac16446061325e17`、`715511d2c22015ace43e665184f0324c5f6a4fdd6876ac5244b8c548114c7fed`。已保留 4 组独立库用于核对，共锁定 24 个临时账号。首轮沙箱只读握手返回 MySQL 2003，工具批准后相同应用配置完成连接。预备沙箱回归在输出部分测试后中止，通过批准后的本机完整回归取得最终结果。

Ontop 探测复用已安装的 5.5.0 CLI 和 Connector/J，输入为同次隔离事实、DEMO Mapping 和 C2 原编译器生成的固定 SPARQL。两主体中仅 SO1002 指向允许的 Key 客户，SO1003 和其他目标被裁剪。该探测验证 C2 查询形状与真实组件，正式运行配置、G1 真实范围与 D2 运算待联调。Neo4j 与文档组件未用于订单履约样板，本轮组件执行为 `NOT_RUN`。

## 命令与实际结果

Python 3.13.8。PowerShell 中设置 `$env:PYTHONPATH='backend/src'`。全量回归另设置 `$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'`。

| 验证 | 实际命令 | 退出码与结果 |
|---|---|---|
| 最终回归 | ` .\.venv\Scripts\python.exe -B -m pytest backend/tests scripts/data_prep/be04/tests -q -rs -p no:cacheprovider --basetemp .tmp/be11-final-regression` | 0。509 通过、0 失败、10 跳过，44.73 秒。含 BE-01 健康/MySQL 只读连接、BE-02 安全、BE-03—10 单元/契约、ABC-VAL 与 BE-04 数据工具。1 条现有 Starlette TestClient 弃用警告。 |
| BE-11 合同 | ` .\.venv\Scripts\python.exe -B -m pytest backend/tests/contract/test_be11_contract.py -q -p no:cacheprovider` | 0。5 通过、0 失败、0 跳过。另纳入最终回归。 |
| 隔离 MySQL 与 Ontop | ` .\.venv\Scripts\python.exe -B -m scripts.poc.be11.isolated_run` | 最终退出 0。内部运行 `python -B -m pytest backend/tests/integration/test_be11_mysql.py -q --tb=short -p no:cacheprovider`，4 通过、0 失败、0 跳过，17.82 秒。Ontop `--version` 与 `query` 退出 0。前三轮退出 1，见上表。 |
| Python 语法 | 对 `backend/src`、`backend/tests`、`scripts/poc/be11` 的 `*.py` 逐个执行 Python 内置 `compile(path.read_bytes(), str(path), 'exec')` | 0，`COMPILE_OK`。 |
| 依赖检查 | ` .\.venv\Scripts\python.exe -B -m pip check` | 0，`No broken requirements found`。 |
| Git 与 TTL | `git -c core.safecrlf=false diff --check`、`git status --short --branch`，`Get-FileHash ... -Algorithm SHA256` | 退出 0。前后 TTL SHA-256 均为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。真库成员读回同摘要及原字节。 |

常规回归跳过的 10 项由专项门控。4 项 BE-11 已在最终隔离入口实测通过。其余 6 项为 BE-03 两项以及 BE-04、BE-05、BE-06、BE-10 各一项，保持历史门控和各自先前证据范围。

## AC-01—10

| 验收项 | 本次状态 | 实测与边界 |
|---|---|---|
| AC-01 | PARTIAL | 真库覆盖原 TTL 字节和确切包、对象/属性/关系读取、已验证标注与草稿分离、不同版本无继承及撤销。正式标注修订证明源仍 `BLOCKED`。 |
| AC-02 | PASSED | 真库读回 OTD/KA、名称/别名和领域过滤、冲突提示与确认、双主体拒绝及确切 B1 IRI。 |
| AC-03 | PASSED | 正式读写路径上的指标与规则专业版本、静态校验、知识型及结构化表达均已验证。非法操作符、任意 SQL 字段、类型错误和缺依赖被拒绝。表达执行仍为 `NOT_READY`。 |
| AC-04 | PARTIAL | 真库验证显式登记、Owner、幂等、失败回滚、版本未自动切换、停用、历史及未知兼容拒绝。B2 正式审核及 G1 生产证明 `BLOCKED`。 |
| AC-05 | PASSED | 真库验证精确端点、非法 IRI、重复幂等、版本漂移、越权、撤回与不自动恢复。TTL 和 B2 的来源与 A5 普通关系分开，Mapping 受影响回归通过。 |
| AC-06 | PARTIAL | B1/B2 按需供给、四种未来内容段、逐项授权、撤销后不可发现及 BE-09 兼容通过。C1 正式有效性接线和标注证明源待验。 |
| AC-07 | PARTIAL | 已复用样板事实并补齐固定预期，真库独立读回、C2 与 Ontop 的单边范围通过。完整 OTD/规则 D2 运行与正式 G1 联调 `BLOCKED / NOT_RUN`。 |
| AC-08 | PASSED | MySQL 8.4.11 隔离显式迁移、跨连接读回、唯一条件、并发冲突、事务回滚、历史与限权负测通过。 |
| AC-09 | PARTIAL | 509 项常规回归与 4 项专项真库通过，小范围 Ontop 实测通过。正式 D/E/F/G、BE-14 联合验收、图与文档组件运行 `NOT_RUN`。 |
| AC-10 | PASSED | 设计、契约、字段映射、交接、能力矩阵、样板及试验限制均已归档。 |

## 修改文件与保护检查

- 调整 A 域 `a123_model.py`、`a123_service.py`、`a123_sources.py`、`a4_model.py`、`a4_service.py`、`a5_mysql.py`。新增 `a4_search.py`、`a5_associations.py`、`be11_professional.py`。
- 调整 B 域 `b1_mysql.py`、`b1_service.py`。新增 `b1_search.py`、`b2_model.py`、`b2_mysql.py`、`b2_service.py`、`b2_validation.py`、`search_content.py`。
- 新增 `backend/tests/contract/test_be11_contract.py`、`backend/tests/integration/test_be11_mysql.py`。新增三份迁移和 `scripts/poc/be11/` 的 `sample.py`、`fixture.sql`、`isolated_run.py`、`ontop_probe.py`、`README.md`。
- 交付设计变更、BE-11 接口合同及本报告。Git diff 中已有文件共 8 个，+172/-25，另有 22 份本轮新增文件。起点带入的未跟踪 V1.1 任务书继续保留。原 TTL、已发布迁移、原项目配置、前端、D/E/F/G、正式基线及历史报告保留原内容。没有执行 Git 写操作。

## 需要协作的事项

生产标注证明、B2 正式审核和 G1 真实双身份的联合装配需要 F/G 负责人确认。D/E 负责人确认受限表达、真实运算范围、支持矩阵和 D3 版本证据。C1 资源正式供给需消费有效性权威。当前阶段无需人工输入测试凭据或重复执行本机验证。BE-12、BE-13、BE-14 分别承接检索质量、上下文增强和真实端到端验证。建议联合签认后将正式采用的接口回写 A/B 详细设计与合同索引。

# T04 ABC 标准初始化工程建设执行报告

2026-12-11（Asia/Shanghai）｜任务单 V1.1｜I-01–07、P-01/P-02、X-01

## 准入与结论

G0 已通过。G1–G4 的候选离线成果已交付并验证。GP 完成管理库方案、离线脚本及现有通用回归。GP2/GX 的方案与对端交接已交付，通用代码变更和真实接线仍待审批。LOCAL **NOT_RUN**。本次唯一工程写入范围为确认的 `modules/ontologymodel/scripts/initialization/supply_chain/` 和本执行记录。

工作树 `C:/enterprise-cognitive-platform`，分支 `codex/t04-abc`，HEAD `864aaa7da24b1bcc665bca649336354cd75dcd06`。开工前保留平台 7 项已修改文件和新增 FactPorts、测试、主设计与历史文档。先读根及模块基线、T04 原文与接口台账、PRE-01 和用户审核材料。正式业务/产品/架构优先，V1.1 授权 I 工件、P/X 方案；正式契约、运行配置写入及跨模块实施须独立批准。 [V1.1 任务单](../05-codex-tasks/T04_ABC标准初始化工程建设_Codex实施任务单_v1.1.md) · [主设计](../../../scripts/initialization/supply_chain/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md) · [PRE-01](PRE-01_只读核查与实施准入报告.md) · [A/B 目标设计](../target-design/target-design-index.md)

用户人工证据 `sqlresult.txt` 的 SHA-256 为 `34db703c1dbe9edfe84bc5c6cd42a67806bb0772eb1538a65b33bf0e02132b6e`。用户管理员查询报告 MySQL 8.4.11、3306、小写模式 1、25/7 基表，并返回 16 个历史 schema 的 100 条管理表匹配。`cognitive_platform_metadata` 未返回，采用待新建正式目标方案。当前实际 DDL、授权、触发器、完整历史库分布、server UUID、图 database 留 LOCAL。当前任务没有使用用户会话、重查旧业务行或盘点旧图。

## 分批交付

| 门禁 | 状态 | 工程证据 |
| --- | --- | --- |
| G1 · I-01 / I-02 | **PASS（离线）** | 独立目录、31 表业务字典、固定观察和日期、独立 SC-01–08 oracle。B1 V1.2.0 从 V1.1 RDF 增量，原类和属性 IRI 仍在。1494 triples，40 类、76 对象属性、163 数据属性。平台包校验层级 1–3 PASS，4 NOT_APPLICABLE。正式语义与版本发布待审批。 [模型及差异](../../../scripts/initialization/supply_chain/ontology/REVIEW.md) |
| G2 · I-03 / I-04 | **PASS（离线）** | 固定种子生成源 31 表/392 行、事实 11 表/226 行，共有表的结构/键/内容摘要一致。以 SQLite 内存回放去掉 MySQL 方言包装的脚本，独立比较双方原结构、记录和物理 FK。图 137 节点/227 边，按源键核对方向、类型、属性及作用域，验证参数包和写入计数失败中止的本地契约。 [生成清单](../../../scripts/initialization/supply_chain/package/manifest.json) |
| GP · P-01 | **PASS（方案及离线）/ NOT_RUN（实际迁移）** | 新管理库 `cognitive_platform_metadata` 的建库 SQL、17 个现有迁移/29 个表定义、配置样例与兼容回退。复用现有域角色、逻辑引用与物理 FK；旧 B3.2 表仅空结构，B2 term guard 为现有迁移基础设施单例。无历史复制/删除。 [管理库方案](../../../scripts/initialization/supply_chain/metadata/PLAN.md) |
| G3 · I-05 / I-06 | **PASS（离线候选）/ BLOCKED（实际发布）** | 用现有 B1 HTTP 导入候选，C1 实际类型验证结构资源参数，A5 校验器检验 3 个关系候选及 3 个图导入清单形状。C2 按已有真实接口计划 A5 派生、校验和激活，未附手写正式 OBDA。A1/A6 及 A4 使用现有接口协作。交付 41 个 B2/B3 候选，B2.1–5 皆有内容、B3.1–5 严格契约可构造。B2.4/2.5 只有离线内容，B2 取数审批、跨存储执行配置、B/C 发布及生效尚缺。 [C1 资源计划](../../../scripts/initialization/supply_chain/package/metadata/resources.json) · [Mapping](../../../scripts/initialization/supply_chain/package/mappings/catalog.json) · [知识工件](../../../scripts/initialization/supply_chain/package/knowledge/seeds.json) |
| G4 · I-07 | **PASS（离线）** | 单入口 `check / plan / prepare`。22 个导出文件逐字节匹配；不同 Python hash seed 重新生成相同包，重复导出返回 `UNCHANGED`，不同内容拒绝覆盖。存量普通平台健康和异域 TTL/A1 烟测通过。 [README](../../../scripts/initialization/supply_chain/README.md) |
| GP2 / GX | **PASS（评审工件）/ BLOCKED（真实接线）** | P2-01–06 列 C1 结构和图、正式来源证明/FactPorts、B2.4/2.5、A4 公共/局部依赖；D/E/F/G 各有最小接口、责任和验收范围。 [待审批事项和人工操作清单](../../../scripts/initialization/supply_chain/validation/LOCAL_HANDOFF.md) |

版本 `t04-supply-chain 1.0.0`。B1 语义包摘要 `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b`，独立 oracle 摘要 `5aea27c26b255556530e0176475fb5edeae2a4cbed9dac158bbc3144ba0bb915`，发布清单文件 SHA-256 `3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125`。

## 实际测试与验收

以下命令在模块根，使用现有 `.venv\Scripts\python.exe`，并按 README 设置 `PYTHONPATH=backend/src`。

| 命令 | 退出码与实际结果 |
| --- | --- |
| `python -B -m scripts.initialization.supply_chain.initialize check` | 0；TTL 层级、源引用和覆盖、图对照、固定场景及管理迁移清单。 |
| `python -B -m scripts.initialization.supply_chain.initialize plan` | 0；三个 schema、22 个工件、九个服务步骤，均为离线计划。 |
| `python -B -m scripts.initialization.supply_chain.initialize prepare --output scripts/initialization/supply_chain/package` | 0；输出 `EXPORTED`。以另一 hash seed 重复，0 且返回 `UNCHANGED`。 |
| `python -B -m scripts.initialization.supply_chain.initialize check --output scripts/initialization/supply_chain/package` | 0；逐文件匹配。 |
| `python -B -m pytest -q -p no:cacheprovider scripts/initialization/supply_chain/validation` | 0；19 个初始化测试通过。含 SQLite 内存回放、RDF/现行契约、双角色、多版本、错误 join、缺证及负授权。 |
| `python -B -m pytest -q -p no:cacheprovider backend/tests/unit backend/tests/contract scripts/data_prep/be04/tests` | 0；1,026 个测试通过。覆盖旧 A4、生命周期、双身份/撤销、B2/C2 及离线 FactPorts。 |
| `python -B -m pip check` | 0；无损坏依赖。两组 pytest 均出现原有 FastAPI/Starlette 的 httpx TestClient 弃用提示，未调整依赖。 |
| `git rev-parse HEAD`、`git diff --check`、开工和收尾 `git status --short --branch --untracked-files=all` | 0。71 项开工状态条目均保留。新增 45 个文件，44 个在独立初始化目录内，另 1 个为本报告。5 份交付说明及报告中的 34 个本地链接校验通过。 |

| 场景 | 实际离线结果 | 真实待验证 |
| --- | --- | --- |
| SC-01 履约 | 3/4 = 75.00%；承诺版次与同版键选择、周期边界、未交付、工厂隔离、零分母；直接结果以独立范围、单位、粒度和角色校验。 | 源结果正式审批与实测 C2 直读的明细调用计数、真实授权。 |
| SC-02 库存 | 现货 120、预留 30、有效在途 70；当前 90、预计 160、需求 180 缺 20；错误联接 410，独立集合键/摘要拒绝混用。 | C2 实际读取、丢页/漂移、来源独立签发与 G 回执。 |
| SC-03 替代 | 4 项证据满足；48 单位按 0.5 换算为 24。逐项反证和缺证、政策差异、已证不适用及未知状态分别断言。 | C1/Neo4j、C2/Ontop、D/F 的跨存储授权和错误传播。 |
| SC-04 齐套 | 叶子 M002 180、M003/M004 各 120。仅 M002 缺 20，存在条件替代 ALT-01；校验 BOM 环、缺版本、预算、共享叶子。 | 受控图路径、多层业务计算、替代占用和 D/F 消费。 |
| SC-05 知识 | 十个类别；B3.2 S01–S06、S04 条件、专业依赖及现有 A4 Bundle v1 请求模型。旧 A4 契约回归覆盖实际服务形状、版本和预算/撤销负例。 | 新知识正式版本经真实 A4 的局部及公共依赖、权限与投影行为。 |
| SC-06 通用 | 隔离普通启动健康、设施领域 TTL/A1 导入，现有跨领域 C1/A5/B2/A6 相关契约通过。 | 实际宿主、真实数据库与完全不部署演示包的业务验证。 |
| SC-07 产能 | WC-N1 在 06-10 的净工时 7，重叠维护合并，WO-01 的两工序与 RT-01 关联。 | 实际关系和图侧按受控接口读取。 |
| SC-08 治理 | 单元/契约涵盖拒绝、版本错误、撤销、旧路径独立、原子回执端口、无证关闭。 | 真实 G 双身份、真实授权/撤权及持久回执。 |

| 验收层 | 候选层面 | LOCAL 状态 |
| --- | --- | --- |
| L1 数据 | **PASS**（结构、内容与图对应离线） | **NOT_RUN** |
| L2 语义 | **PASS**（候选包解析及结构兼容检查） | **NOT_RUN**（正式审核/生效） |
| L3 知识、元数据 | **PASS**（隔离契约和计划）；B2.4/2.5 正式写入 **BLOCKED** | **NOT_RUN** |
| L4 运行配置 | 配置派生计划已交付 | **BLOCKED**（身份、实际结构、Ontop ACTIVE 和 Neo4j） |
| L5 ABC | 离线样板与存量回归通过 | **BLOCKED**（C1 图、事实来源签发与完整链路） |
| L6 E2E | X 交接已交付 | **BLOCKED**（G 持久回执及实际 D/F/E 消费） |

## 变更边界和交接

新增初始化源码、场景清单、生成工件、专用测试和四份配套说明，以及本执行报告。主设计原文、既有脚本/TTL、平台管理代码、正式迁移及契约、D/E/F/G、前端和运行配置仍沿原版本。实际数据库、图、账号、已有测试库和运行进程无操作。没有新增依赖、外部秘密、Git 暂存、提交或推送。M02 剩余实例/DDL 核验和 M03–M08 待集中处理，详见 LOCAL 清单。工程实现选择交付候选版本，保留原 25 表名和本任务需要的字段，实际历史调用字段兼容由目标所有者复核。下一任务为独立审批的 LOCAL 或需要先完成的 P-02/X 联合事项。

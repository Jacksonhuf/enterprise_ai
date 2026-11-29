# BE-13 执行报告

执行日期为 2026-11-28（Asia/Shanghai）。BE13-D01—D12 设计状态为 CONFIRMED。工程、隔离验证与生产接线证据分别记录。生产 G1、审核/撤销及 C1 有效性尚无正式提供方，D/E/F/G 联合验收待 BE-14。

## S0 仓库与依据

`master` 的执行基线为 `3149248`，本地跟踪引用为 `origin/master`。此 HEAD 已含 BE-11/12。开始时只有用户的未跟踪任务书 `docs/development/BE-13_b3_2_analysis_method_and_context_enhancement.md`，保留原文件。基线依据为 CAP-004、CAP-017、DEC-037、产品 §6.4 / PAGE-B32-01—03、架构 A4/B/C 边界、A-API-01—10、G-SEC-01—09 和工程交接。旧报告成绩只作历史参考。

| 查证结果 | 处理 |
|---|---|
| EXISTS / USABLE | KEEP A1–A3 身份/元数据/Owner，A5 普通关联和 Mapping，A6 生效和通知。复用 BE-09 三层读取与 BE-12 投影、检索、游标和复核 |
| EXISTS / USABLE | KEEP B1 包及确切 IRI、B2 不可变专业定义、C1 元数据及 C2 受控查询口。复用 BE-11 专业样板和原 TTL，保持四项 B2 定义及事实夹具 |
| NEEDS_ADAPTER | ADAPT B1 精确局部结构、B3.2 检索和发布适配、C1 脱敏资源投影。正式 C1 有效性与耗用权限由可信装配提供 |
| MISSING | ADD B3.2 管理、显式迁移、确切 B3.2 审核接缝和 A4 组合服务。F/G 和 D/E 在本仓库缺可供联合验证的正式实现及证明 |
| OPEN / DEFER | 委托身份、应用范围、维护身份和游标密钥的生产装配，B1/B2/B3.2 正式审核与标注、C1 正式有效性、G2 审计和完整 OTD。BE-14 按联调所有权处理 |

## S1–S3 工程交付

- B3.2 的六组专业内容、路径和引用独立于 A1–A6 目录控制。快照只追加，使用稳定键、单调修订、确定摘要、预期修订及等价写入重试。真实引用经 B1/B2/C1 公开服务校验。
- A1 的 `B32_METHOD`、A2 的 `B3`、A3 Owner、A6 审核和正式生效均使用原权威。A6 提交后自动通知 A4，V2 草稿与当前 V1 隔离。A4 检索只使用核验过的投影或实时权威。
- A4 的 Python Bundle 按明确主引用、步骤/视角和深度组合。返回经过两次观测的专业正文、实际来源、关系和确切版本。未选择但获准的条件依赖可供引用。保留旧 REST 和单资产摘要；组合入口也可为单个资产供给正文。缺 BE-08 执行兼容证明时保持 NOT_READY。
- 固定样板为“订单履约及时性分析方法与路径”，有五视角、六步骤。沿用原供应链 TTL 文件及 `urn:enterprise-cognitive-platform:supply-chain#` 命名空间。TTL SHA-256 为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。复用 KA、OTD 术语、OTD 指标与交付异常规则。C1 验证注册了实际由仓库既有样板说明定位的隔离文档资源。Context 场景未读业务事实，未导入历史 4 客户/5 订单/7 承诺。

## S4 环境、迁移与可靠性

Windows 本机 Python 3.13.8 和仓库 `.venv`，依赖来自根 `requirements.txt`。通过项目安全配置加载器连接已识别的本地 MySQL 8.4.11，实例指纹 `6b9d0cbbf615f955`。每轮使用随机后缀独立元数据 schema，创建 B1、B2、B3.2、C1、A123、A4、A5、A6 八个本轮专用账户。子进程只收到隔离账户认证；结束锁定并查询核实。账号及 schema 保留作回执。

| 本轮专用写入 | 权限和边界 |
|---|---|
| `b32_version` | 本专业 SELECT、INSERT，不具备 UPDATE。并发重复修订由主键保护并实际验证 |
| `a4_search_projection` | A4 自表 SELECT、INSERT、UPDATE 及代次比较；B3.2/C1 私表均未授权给 A4 |
| C1 | 来源和资源仅 SELECT/INSERT，资源来源关系读权限。无凭据/连接权限供给 A4 |
| A123/A5/A6/B1/B2 | 沿用现有隔离表级配置。每域独立连接，应用服务协作 |

显式应用 B1 001、A1/A2/A3 001 和 002、A6 001、B2 001、A5 004、A4 001、C1 001，再应用 `a1_a2_a3/003_allow_b32_binding.sql`（SHA-256 `f8fd7357fb6eecbb34c26a1f0eb61077b3222f3635f79b9200ff1886a8ccce17`）及 `b32/001_create_b32_versions.sql`（`2f6a0aa708a82e38593c67cf6f8da114c0bfb4565d2b89809f355ef68f12d1c0`）。运行器打印各迁移摘要及表级角色配置。独立连接重建服务后按精确摘要读回。同一预期修订的并发异内容编辑只保存一个后继，异常事务插入回滚。禁止操作实测为 MySQL 错误 1142。

同一隔离执行覆盖 V1/V2 发布自动投影、V2 草稿隔离、旧 exact 拒绝。后续故障夹具使 V3 真实激活后保留旧物理行，Discover 返回实时 V3，读时重建机制用当前权威修复。正常 A6 停用失效，再生效恢复，旧投影代次写入拒绝。隔离身份、审核、标注、C1 有效性和兼容证明均由作用域受控的测试提供方注入。

### 最终隔离结果及迭代

最终库 `ecp_be13_8c3aca09_meta`，专项退出 0，10 通过、0 失败、0 跳过，52.55 秒。8 个账户已锁定。前六轮 schema 保留，各 8 个本轮账户也均锁定。以下为实际过程，验收以最终代码为准。

| 独立 schema 后缀 | 实际结果 | 处理 |
|---|---|---|
| `fd42f551` | 3 通过、3 失败 | Discover 复用已核验有效版本，修正主要资产顺序和预算限制断言 |
| `8972c67b` | 5 通过、1 失败 | 去除新增类型的旧单资产入口内部嵌套读取，保持原摘要和两秒语义 |
| `491e58a4` | 9 通过 | 继续补来源页、必需 C1 缺证明、受控循环、V2 正常自动换版和 V3 故障测试 |
| `a22d54e5`、`ff86b72f` | 各 9 通过、1 失败 | 来源页在既有代码中逐条重新读取整组关系。改为统一复核一次，最终保留原五秒预算 |
| `102e6451` | 10 通过、0 失败 | 完成正式范围、版本、关系、预算、故障及固定场景实测 |
| `8c3aca09` | 10 通过、0 失败 | 补齐组合 GOVERNANCE 视图后全量复跑专项，确认登记/停用摘要可见且无专业正文 |

沿用迁移的 SHA-256 由最终运行输出核对。

| 既有迁移 | SHA-256 |
|---|---|
| `b1/001_create_b1_semantic_assets.sql` | `776fbbeee7c26dafdda888d677ffceb68d5b8b94865236b23b405a7c57cfaf74` |
| `a1_a2_a3/001_create_a123_assets.sql` | `217f995fa4bbc17751a0a7bda5c618f0cfdca6bc8f08da8d1608b53e95da4d86` |
| `a6/001_create_a6_lifecycle.sql` | `ab29f995164ba99023d83e1dd457c396d2ba6545dc467d248199d08d5edc37f8` |
| `a1_a2_a3/002_allow_b2_binding.sql` | `58c8846027b41ddfd80e73dcbe5740de24e14e65adaa4fe735d395f4c08b51c1` |
| `b2/001_create_b2_definitions.sql` | `fd488718b854cb0bd3cc907988876593b3df3be047837b48ac16446061325e17` |
| `a5/004_create_a5_ordinary_association.sql` | `715511d2c22015ace43e665184f0324c5f6a4fdd6876ac5244b8c548114c7fed` |
| `a4/001_create_a4_search_projection.sql` | `896b9dc7e2ba54c46ca11c5a4a1b1a1d56a5e376d7311f10e3b037dbd5b3b203` |
| `c1/001_create_c1_metadata.sql` | `3aad28b469a3f8083f0faffa3453234c19e433b4c2489e1ec97ee04e14afefcc` |

### 固定消费场景及本机轻量观测

以下数据为最终运行的同步观察时长及紧凑 UTF-8 JSON 大小，含两轮必要复核，测试程序固定选择。它不代表生产 SLA、真实 F 或实际 OTD 计算。

| 场景与固定预期 | 实际耗时 / 字节 | 主引用 / 内容 / 关系 | 实际断言 |
|---|---|---|---|
| T01 一层，选方法和两个术语 | 5,900.8 ms / 37,521 | 3 / 7 / 20 | 授权 Discover 返回方法、指标和术语，B3.2 来源页含四类供给，一层留下合法补取引用 |
| T01 两层，精确补齐 | 5,934.9 ms / 46,579 | 3 / 13 / 20 | 订单 IRI 共用一份正文并保留多条真实依据，术语/指标分开，含授权 A5 一跳和条件补取 |
| T02 术语定义 | 1,177.3 ms / 10,341 | 2 / 4 / 2 | 仅选 KA/OTD 和确切 B1 依赖，未装载 B3.2 或整个模型 |
| T03 正式指标 | 2,639.3 ms / 35,141 | 1 / 11 / 12 | 口径、表达及 B1 精确字段完整，执行 `NOT_READY` |
| T04 承诺调查 | 1,959.2 ms / 24,339 | 1 / 7 / 7 | 选 S4、保留条件与限制、取得实际规则和语义 |
| T05 C1 有权 | 1,285.3 ms / 8,933 | 1 / 3 / 2 | 真实 C1 元数据、类型、修订和有权描述，无物理位置及正文 |
| T05 C1 无权 | 831.0 ms / 7,709 | 1 / 2 / 1 | C1 端点和绑定正文段裁剪，和缺有效性证明的安全输出一致 |
| 裁剪预算反例 | 786.3 ms / 7,718 | 1 / 2 / 1 | 预算为两内容单元时剪去可选 S5 供给并记录 `BUDGET`，必需另有拒绝测试 |
| T06 停用再生效 | 3,658.5 ms / 34,748 | 1 / 6 / 19 | 生效代次 5，V3 最新，旧引用拒绝，投影自动恢复 |

样板峰值为 13 内容单元、20 关系、46,579 字节、5.93 秒。独立组合上限取 24 单元、64 关系、196,608 字节、15 秒，给多主资产、大正文和双观察留出余量。调用方可缩小预算。B1 局部结构、条件引用和深度裁剪在结果中明示。服务提供方须自行限制 I/O。旧单资产和 Discover 保留既有上限。

### 命令与实际回归

以下命令在仓库根目录运行。Python 使用 `.venv\Scripts\python.exe`，`PYTHONPATH=backend/src`。pytest 禁用插件自动加载和缓存，隔离运行器负责创建本轮门控和子进程环境。

| 命令 | 退出码 | 实际结果 |
|---|---:|---|
| `python -B -m scripts.poc.be13.isolated_run` | 0 | 最终 10 通过、0 失败、0 跳过，覆盖 T01–T06，最后 8 个账号已锁定 |
| `python -B -m scripts.poc.be12.isolated_run` | 0 | 5 通过、0 失败、0 跳过，58.61 秒，20/20 固定查询。新增隔离库 `ecp_be12_f940475f_meta`，6 个账号已锁定 |
| `python -B -m pytest backend/tests -q -p no:cacheprovider` | 0 | 最终 501 通过、0 失败、25 跳过，43.94 秒 |
| `python -B -m pytest -q -p no:cacheprovider scripts/data_prep/be04/tests` | 0 | 18 通过、0 失败、0 跳过，使用受控夹具 |
| `python -m pip check` | 0 | 无依赖冲突 |
| 直接用 Python `compile` 检查后端源码及 BE-13 脚本 | 0 | 64 个 Python 文件语法通过 |
| `git -c core.safecrlf=false diff --check` | 0 | 已跟踪差异检查通过 |

常规回归的 25 个门控跳过包括 BE-13 的 10 项和 BE-12 的 5 项，两者已各自独立实跑。其余 10 项属于 BE-03/B1、BE-04/C1、BE-05/A5、BE-06、BE-10 和 BE-11 的历史独立验证门控，无本轮激活。此次保留现有 Starlette TestClient 对 httpx 的弃用提示。真实 Ontop/Neo4j/文档执行与完整 OTD 未在本轮运行。

### 验收矩阵

| 验收 | 状态 | 主要实际证据 |
|---|---|---|
| AC-01 | PASSED（隔离） | `test_management_and_mysql_permissions`、`test_t06_concurrent_edit_lifecycle_and_projection_recovery`，真实版本/摘要读回、校验、分页及并发写入 |
| AC-02 | PARTIAL | T01–T05、`test_required_c1_publication_without_proof_and_bounded_cycle` 验证精确专业引用及真实隔离 C1。正式有效性证明 BLOCKED，D/C2 联合运行 NOT_RUN |
| AC-03 | PASSED（隔离） | `test_t06_concurrent_edit_lifecycle_and_projection_recovery`，含缺专业审核拒绝、必需依赖拒绝、正常发布和故障恢复 |
| AC-04 | PASSED（隔离） | `test_t01_discover_and_two_layers_deduplicate` 的正式筛选、精确引用和专业来源页，T06 实际失效和替换 |
| AC-05 | PASSED（隔离） | T01、T02、T04、多资产和单资产兼容、`test_bundle_shape_and_a4_http_compatibility` |
| AC-06 | PASSED（隔离） | T01、T04、`test_required_c1_publication_without_proof_and_bounded_cycle`、`test_level_version_scope_and_budget_fail_closed`。循环由受控依赖接缝模拟，正式数据使用真实读取 |
| AC-07 | PARTIAL | 双身份不对称、应用范围、读中撤销、旧 exact、B1 标注撤回、可信兼容、C1 脱敏及无证 NOT_READY 通过。生产 G1/审核/撤销证明 BLOCKED |
| AC-08 | PASSED（隔离） | 最终 MySQL 运行、跨连接一致性、并发、回滚、私表实测拒绝、投影故障重建、账户核验 |
| AC-09 | PASSED（本轮范围） | T01–T06 确定性样板及上表观测。真实 F/LLM、正式 Ontop 联合执行 NOT_RUN |
| AC-10 | PASSED（本方） | 两份增量迁移、确定性样板、可重跑工具、实际契约、设计和报告。跨团队候选为 PROPOSED / PENDING_PEER_CONFIRMATION |

## 本方交付与协作

实际协议、F 调用示例、G1/G2、D/E 联验见 [BE-13 契约](../../../contracts/BE-13_b3_2_and_context_contract.md)。设计映射和正式基线修订建议见 [实施设计](../BE-13_b3_2_and_context_design_changes.md)。C2 现有受限查询支持单类、单属性或一跳关系、授权 IRI 范围和受限计数。本轮没有联验多边、多字段、承诺择取与按期比较/分组/比率/空值。真实 F 规划、可信企业双身份和权限推送、C1 实际生产可用性及 D3 证据需 BE-14。跨团队接缝仍为 PROPOSED / PENDING_PEER_CONFIRMATION。

可重跑入口为 `scripts/poc/be13/isolated_run.py`，样板在 `scripts/poc/be13/sample.py`。独立迁移随运行器显式执行。可用受信装配调用 `A4Service.rebuild_projection`，现有 `scripts/poc/be12/rebuild.py` 可直接接受受信模块 factory 和授权资产 ID。保护目录检查覆盖原 TTL、前端、部署、G 源码及正式基线。Git HEAD 保持原提交，无暂存、提交或同步操作。

## 文件与 Git 差异

| 范围 | 文件 |
|---|---|
| A 增量 | `a123_model.py`、`a123_service.py`、`a123_sources.py`、`a4_model.py`、`a4_rank.py`、`a4_search.py`、`a4_service.py`、`a6_service.py`，新增 `a4_bundle.py`、`be13_professional.py` |
| B/C 增量 | `b1_search.py`、`c1_service.py`，新增 `b32_model.py`、`b32_mysql.py`、`b32_service.py` |
| 测试 | `backend/tests/unit/test_b32_definition.py`、`backend/tests/contract/test_be13_context_contract.py`、`backend/tests/integration/test_be13_mysql.py` |
| 迁移与脚本 | 上述两份新增 SQL 与 `scripts/poc/be13/` 两份脚本 |
| 协议与报告 | 新增 BE-13 契约、实施设计及本报告。BE-09/11/12 契约各增加一条兼容指引 |

Git 已跟踪差异为 13 文件、264 行新增、28 行删除。另有本任务新增的 15 个文件，原任务书单列为执行前已有用户文件。HEAD 保持 `3149248`。当前没有需要用户处理的本方执行步骤。

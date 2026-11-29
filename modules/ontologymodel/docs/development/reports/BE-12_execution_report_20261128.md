# BE-12 A4 认知资产统一发现执行报告

执行日期为 2026-11-28（Asia/Shanghai）。BE12-D01—D09 的专项设计状态为 CONFIRMED。隔离环境结果和外部生产验证按下文分别记录。

## S0 仓库、业务边界及实施范围

执行起点为 master，HEAD 2b518ec，跟踪 origin/master。BE-11 的已修改和未跟踪交付均纳入核验，作为当前实现使用。工程依据为 [当前正式基线索引](../../00_current_project_baseline_index.md)、[BE-12 任务书](../BE-12_a4_asset_discovery_enhancement.md)、[BE-09 公开契约](../../../contracts/BE-09_a4_discovery_context_contract.md)、[BE-11 公开契约](../../../contracts/BE-11_cognitive_asset_contract.md)。

| 实际范围与路径 | S0 状态/处理 | 权威、依赖及验证 |
|---|---|---|
| A1–A3，a123_service/a123_mysql | EXISTS / USABLE，KEEP + ADAPT | A1 稳定身份和绑定，A2 元数据有独立修订，A3 Owner 有独立权威与授权。list_assets 接收有权 ID，枚举由可信 DiscoveryScope 提供。A2 提交后增加投影通知。BE-06 回归及真库 A2 更新通过。 |
| A4，a4_service/a4_rest/a4_search | NEEDS_ADAPTER，ADAPT + ADD | BE-09 两个 GET、三层 Context 与默认关闭的可信请求依赖；BE-11 search_projection 可按需供给。新增可选检索装配、A4 MySQL 投影及签名游标。真实运行验收见下。 |
| A5，a5_associations/a5_mysql | EXISTS / USABLE，KEEP + ADAPT | A5 普通关联和 Mapping 独立。普通关联版本端点、授权、撤回保留。公开批量活动读取提供反向邻接的输入。存储只由 A5 读取。 |
| A6，a6_service/a6_mysql | EXISTS / USABLE，KEEP + ADAPT | A6 与专业审核绑定确切版本、摘要和生效修订。增加有权最新事件批读和提交后通知。B1/B2 草稿及审核规则沿用原服务。 |
| B1，b1_service/b1_search | EXISTS / USABLE，KEEP + ADAPT | 既有按包版本和摘要读取 TTL 派生索引，增加整包供给及单元有效标注修订精确核验。标注生产证明 MISSING。 |
| B2，b2_service/be11_professional | EXISTS / USABLE，KEEP | TERM/METRIC/RULE 有独立专业版本、内容、依赖、摘要。复用现有可选装配和审核口，正式审核提供方 MISSING。静态通过仍须正式执行证明。 |
| C1/C2，c1_service/c2_service | NEEDS_ADAPTER，DEFER | C1 有公开资源元数据读取，正式资源有效性、A4/G1 接线待落实。C2 保持 BE-08/10 公共契约范围。 |
| D/E/F/G 公开协作 | G1 本方接口 EXISTS，正式提供方 MISSING，DEFER | 仓库实际有 G1 默认拒绝接口和 BE-02/08/09/10/11 交接约束。没有本轮可用的正式 D/E/F 联调交付。D2 严守五类，E 使用独立服务目录，F 负责 LLM 计划与选择，G 负责真实双身份及实际范围。 |

保留已有未提交工作。专项没有发现须改变正式架构的冲突。采用既有 Python 模块化单体和 A/B 公开接口；A4 仅有派生写入权威。生产接线使用已有可信依赖挂载，正式运行验证独立于隔离装配。

## S1—S3 实施与证据

- 迁移建立 A4 自有投影表，按正式资产 ID 汇聚 A1/A2、A6 生效与 B1/B2 专业内容。真实 B1 模型包含 215 个供给条目（1 个包、214 个内部单元），四个 BE-11 专业定义各一条。新服务实例使用新连接读回并完成检索。迁移以显式命令执行。
- 测试覆盖库存初始化、重建幂等、草稿不入表、首次生效、新草稿隔离、无审核拒绝、新版本替换、停用空文档、重新生效、A2 元数据、B1 标注生效及撤销、A5 撤回及隐藏变化不产生可见差异。写入故障下旧物理行留存，查询基于核验后的新权威值，关键权威故障返回 503，显式重建恢复。两连接同代次竞争只有一方提交，旧代次写被拒绝，回滚保留原代次。A4 账号读取 A1 私表被 MySQL 以 1142 拒绝。
- Discover 以目录摘要和精确专业内容分源，进行确定性匹配。增强入口按授权过滤后匹配、计算分值、扩展一跳及分页。响应明确区分无匹配、候选集合完整、解释受限和请求失败。当前 TTL 结构一跳限同一确切包；跨资产的显式版本引用由 A5/B2 供给。
- 安全负测覆盖 User 和 Agent 分别撤权、实际应用范围、专业段隐藏、关联隐藏、请求处理中撤权、游标跨主体/跨查询/范围变化、旧引用、错误摘要及标注撤销。隔离套件没有观察到隐藏词或边影响结果，也未观察到无证 READY。G1、B1 标注、B2 审核使用明确的隔离提供方。
- Legacy Discover 保留无查询目录和 next_after。现有 Get Context 三层可消费新精确引用，B2 示例的 EXECUTION_CONTEXT 返回 NOT_READY。F/G 工具消费、D/E 边界与 BE-13 交接见 [实际契约](../../../contracts/BE-12_a4_asset_discovery_contract.md)。候选接线状态为 PROPOSED / PENDING_PEER_CONFIRMATION。

## S4 真库、组件及账号处理

Python 3.13.8、mysql-connector-python 26.7.0、MySQL 8.4.11。通过应用配置加载器连接已知本机开发实例，校验 UUID 和端口，脱敏实例标识为 6b9d0cbbf615f955。未安装或替换依赖。新建 BE-12 独立元数据 schema 与 B1、B2、A123、A5、A6、A4 六个表级账号，专属角色按表授予写操作，A4 只持有 A4 表 SELECT、INSERT、UPDATE。临时密码自动生成并由进程/驱动注入。

最后验收库 ecp_be12_8d05b36d_meta 保留，6 个账号全部锁定。前序复测库 ecp_be12_4e9b8997_meta、ecp_be12_a2de5785_meta、ecp_be12_5d1e898d_meta 保留，各自六个账号均由运行器验证已锁定。历史 BE-11 隔离资源未被使用。查询不依赖事实库，无新增事实 schema，无订单重导。本轮源 TTL SHA-256 为 e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3，与 BE-11 复用证据一致。沿用 BE-11 六份元数据迁移，并显式执行 A4 增量 SQL，SHA-256 为 896b9dc7e2ba54c46ca11c5a4a1b1a1d56a5e376d7311f10e3b037dbd5b3b203。

首轮真实测试 1 通过、3 失败，单条重复复核消耗 2 秒预算。A6/A5 改为有界批读并复用请求内已核验端点，保持原预算。第二轮 2 通过、2 失败，检查实际证据后纠正测试误把反向候选归给起点，以及 HTTP 空标注版本的请求构造。第三轮和最终轮各 5 通过。最终轮包含撤权发生在请求内、隐藏 A5 关系撤回前后输出一致及 C1 明确受限的断言。

### 固定检索质量

缩写 b1 为供应链 TTL 包，ka 为重点客户术语，otd 为 OTD 术语，metric 为订单履约及时率指标，rule 为交付异常判定规则。预期字段列检索至少需出现的资产；标记首位时要求 Top-1。实际顺序来自最后真库验收，平分时由稳定 A1 ID 决定。

| 查询 | 固定预期 | 实际顺序及要点 | 耗时 ms | 结果 |
|---|---|---|---:|---|
| KA | ka 首位 | ka → metric → b1 | 1107.5 | PASS |
| 重点客户 | ka 首位 | ka → metric → b1 | 941.3 | PASS |
| Key Account | ka 首位 | ka → metric → b1 | 802.7 | PASS |
| OTD | otd 首位，含 metric，B2 反查 | otd → rule → metric → b1；metric 有 B2 INCOMING | 831.9 | PASS |
| otd | otd 首位，含 metric | otd → rule → metric → b1 | 968.0 | PASS |
| ＯＴＤ | otd 首位，含 metric | otd → rule → metric → b1 | 819.8 | PASS |
| 指标 A1 ID | metric 首位 | metric → otd → b1 → ka | 880.8 | PASS |
| 订单履约及时率，类型限指标 | metric 首位 | metric | 222.8 | PASS |
| 订单履约及时率，无类型筛选 | 保留 otd 和 metric 歧义 | otd → metric → rule → b1 → ka，ambiguous=true | 930.9 | PASS |
| 交付异常判定 | rule 首位 | rule → otd → b1 | 1022.6 | PASS |
| CustomerOrder 完整 IRI | b1 首位，CustomerOrder CLASS | b1 → otd → metric，确切版本/摘要/IRI | 935.2 | PASS |
| CustomerOrder | b1 首位，CustomerOrder CLASS | b1 → otd → metric，确切版本/摘要/IRI | 1183.9 | PASS |
| 客户战略等级 | b1 首位，priority_level，含 metric | b1 → metric → ka，DATATYPE_PROPERTY | 950.5 | PASS |
| CustmerOrder | b1 首位，CustomerOrder CLASS | b1，单次编辑距离命中 | 1018.2 | PASS |
| 履约及时 | 含 otd、metric | otd → metric → rule → b1 → ka | 1251.0 | PASS |
| customer_ref | b1 首位，OBJECT_PROPERTY 与 TTL 正向边 | b1 → metric，B1 OUTGOING | 892.8 | PASS |
| priority_level | b1 首位，含 ka 与 A5 反查 | b1 → metric → ka；ka 有 A5 INCOMING | 827.3 | PASS |
| KA 客户的 OTD 为什么下降，另给原始/扩展线索 | 含 ka、otd、metric | b1 → otd → ka → metric → rule | 829.6 | PASS |
| OTX | 无推荐 | NO_MATCH | 1037.1 | PASS |
| 举重决赛场次 | 无推荐 | NO_MATCH | 943.9 | PASS |

固定断言 20/20，指定首位 15/15，要求候选 Recall@10 为 27/27，6 项确切单元断言与 3 项指定来源/方向关系断言通过。诊断 MRR 0.972（18 条有预期候选的查询）；非穷举相关性标注，本轮未计算 Precision。固定查询 20 次范围 223–1251 ms，中位 938 ms，最近秩 P95 1184 ms。B1 初始化 311 ms。独立合成模型 360 个 Class（含包级记录共 361 条），显式重建 348.3 ms，首次查询 432.3 ms，其后 5 次 322.9–458.0 ms，合计 6 次。合成模型使用单独审核证明。计时包含两轮权威观测与投影读取，隔离环境不构成生产 SLA。未测数据库调用次数及万级负载。

### 命令及结果

| 命令（项目 .venv Python，PYTHONPATH=backend/src） | 最终实际结果 |
|---|---|
| python -B -m scripts.poc.be12.isolated_run | 退出 0，5 通过、0 失败、0 跳过，50.73 秒；含固定 20 查询、持久化、并发、权限及性能。 |
| python -B -m pytest backend/tests -q -p no:cacheprovider --tb=short -rs（PYTEST_DISABLE_PLUGIN_AUTOLOAD=1） | 退出 0，495 通过、0 失败、15 跳过，52.99 秒。 |
| python -B -m pip check | 退出 0，未发现依赖冲突。 |
| python -B -m compileall -q backend/src scripts/poc/be12 | 退出 0。 |
| git -c core.safecrlf=false diff --check；Get-FileHash 原供应链 TTL | 退出 0，已跟踪 diff 无空白错误，TTL 摘要一致。 |

常规回归的 15 跳过中，BE-12 真库 5 项已通过独立入口；BE-11 隔离 4 项本轮 NOT_RUN；原 A5、B1 两项、BE-06、BE-10、C1 共 6 项历史门控本轮 NOT_RUN。历史 BE-11 的 509 项通过数保留为历史结果。本轮合计实际通过 500 个测试实例，其中 5 个来自独立 BE-12 真库运行。正式 Ontop/Neo4j/文档、完整 OTD 及 D/E/F/G 联合执行状态为 NOT_RUN。本轮 Starlette TestClient 发出既有 httpx 兼容弃用警告。

## AC-01—10

| AC | 状态 | 本轮证据 |
|---|---|---|
| AC-01 | PARTIAL | 真实 B1/B2 供给、原 TTL 和专业数据、四组结构、B2.4/2.5/B3.2 安全内容段合成断言。C1 正式有效性接线 BLOCKED。 |
| AC-02 | PASSED | 真实迁移、新连接读回、服务重建、库存初始化和重复重建。 |
| AC-03 | PASSED（隔离） | 草稿/生效/新版本/停用/重新生效、元数据、标注与撤销、A5 撤回、写失败与重建、并发和回滚。生产标注证明 BLOCKED。 |
| AC-04 | PASSED | 基础目录兼容、20 条固定检索的名称/别名/标准化/近似/类型，真实 A2 领域/标签筛选。 |
| AC-05 | PASSED | 固定预期、逐条排名、歧义和无匹配，诊断指标见上。 |
| AC-06 | PASSED（隔离） | 确切 IRI/版本/摘要/类型及 TTL、A5、B2 一跳证据、撤回和失效。 |
| AC-07 | PARTIAL | 隔离负测通过，MySQL 私表拒绝真实验证。正式 G1、B1 标注与 B2 审核证明 BLOCKED，生产零泄漏与就绪结论 NOT_VERIFIED。 |
| AC-08 | PASSED（本方） | REST 兼容、三层 Context 和精确引用，F/G 工具描述及 D/E/G、BE-13 交接已入合同。跨团队接线待确认。 |
| AC-09 | PASSED（本地范围） | 真库与性能实测、常规 BE-01—11 回归。本轮旧隔离门控及外部联调逐项按 NOT_RUN 记录。 |
| AC-10 | PASSED | 实际设计、合同、固定夹具、显式迁移、维护工具、真实隔离入口和报告归档。 |

## 文件与差异

- A4 新文件 a4_mysql.py、a4_rank.py；增强 a4_model.py、a4_rest.py、a4_service.py、a4_search.py。新增表、持久化写代次、受控评分、查询和精确引用。A4 search_sources 延续 BE-11 既有工作区文件。
- A2/a123_service.py 与 A6/a6_service.py 增加提交后通知；a6_mysql.py 增加最新事件批读。A5/a5_associations.py、a5_mysql.py 增加有权活动关联批读。B1/b1_search.py 复用原内容序列化并增加整包供给和确切标注检查。
- 新增 backend/tests/contract/test_be12_discovery_contract.py、backend/tests/integration/test_be12_mysql.py；scripts/poc/be12 的 evaluation.py、isolated_run.py、rebuild.py；scripts/migrations/a4 的显式迁移。复用 scripts/poc/be11/sample.py、ABC-VAL TTL 导入和专用隔离辅助代码。
- 新增 BE-12 合同、工程设计与本报告。BE-09/11 合同追加兼容增量链接。正式基线、专业样板、前端、D/E/F/G 源码和既有迁移文件沿用仓库输入。Git diff 基于仍未提交的混合工作区，列表按本轮实际触及文件归属。没有 Git 写操作。

生产部署须先落实 G1 实际应用范围、为 A4 维护提供批准身份与安全密钥托管，并接入 B1 标注和 B2 审核生产证明。C1 待正式资源有效性来源。待协作确认后建议更新 A4 正式工程索引与 G1 生产接线文档。BE-13 承接多资产 Context 与 B3.2，BE-14 承接真实跨团队联合执行；当前无需负责人为本轮隔离验证补做确认操作。

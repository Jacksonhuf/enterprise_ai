# T04-04C-3B-R1 FactPorts 接缝与本地 MySQL 阻塞台账

2026-12-10，A/B/C 内部记录。承接 [C-3 阻塞台账](T04-04C-3_真实组件验证结果与阻塞台账.md)。当前没有对外派发实施事项。所列接缝为内部类型或后续提案，公开契约及 O-B03/O-B04/O-B05/O-B06 状态沿用现行记录。

## 已实现的调用边界

`build_abc_providers` 在显式给出 `FactPortProviders` 完整三方和 `B2Dependencies.metric_source_reader` 后才公布内部 callable `c2_facts`。真实 `B2Service` 先校验具体指标的 ID、版本及摘要、选定来源、有效期和切片。适配器比较各集合在 B2/C2 中的逻辑资源和业务键、单位、粒度、时间角色、共同维度与审核号。现有 C2 检查 A5 发布代及摘要、B1/A6 生效、C1 资源、ACTIVE 与装载证明，并对真实授权两主体复核。内部可选装配、C2 路由和数据权限相互独立。 [装配入口](../../../backend/src/cognitive_platform/abc_provider.py#L293) · [适配实现](../../../backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py) · [C2 核验](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py#L499)

| 接缝或环境 | 状态 | 实际可用与缺口 | 最小输入、输出及权威 |
| --- | --- | --- | --- |
| `resolve` 业务审批 | `BLOCKED_OWNER_INTERFACE`（真实） | 已接 `B2Service.plan_metric_acquisition`，能核对已有逻辑计划。B2 原有审批读口与实际获取来源审批并非同一端口。默认宿主没有可用的 `metric_source_reader`，也没有把精确 C2 计划版本映射到 B2 的正式受信绑定解析。 | B2/已有平台审批权威负责精确 `B2Reference`、FACTS 焦点选择、类型化切片、来源及审核有效期。计划拥有方以已验证委托和精确请求返回具有请求、配置及身份摘要的 `ReviewedFactPlan`。同一计划修订须稳定绑定相同 B2 专业版本。 |
| `resolve` 来源侧证明 | `BLOCKED_SOURCE_EVIDENCE` | A5/C1 和现有依赖解析可核对版本和配置。未见当前来源实际签发共同快照和独立覆盖清单。 | 数据/C1 所有者在已批准的范围内提供不可变批次、共同观察及有效窗口、每集合权威键/范围/行数/内容摘要。同一观察的关系由数据方签发并可验证。保留数据拥有方输出，不从读回页反推清单。 |
| `read` 限时专业查询 | `BLOCKED_OWNER_INTERFACE`、`BLOCKED_ENV`（真实） | 适配器已委托 `ControlledFactReader.read`。现成旧 LIST/COUNT 没有完整的分集合批次、键覆盖、页终态和实读来源证明语义。Ontop 本机候选端口未连通。 | C2/Ontop 所有者提供内部受控专业接口，用核验后的 `Binding`、批准集合、总超时和限制读取。实际 `FactRead` 返回批次、配置摘要、授权范围引用、完整页、独立读回引用和时点。无法复用旧受控表达时，单独评审最小 C2 查询接口形状；候选改动限 C2 查询与 Ontop 专业适配。 |
| `record` 原子持久回执 | `BLOCKED_G_EVIDENCE` | 装配只委托 `DurableFactRecorder.record`，现有旧 `AuditPort` 的事件回执没有给出新多集合原子整包证明。C2 仍比较实际事件和全套集合回执后才披露事实。 | 实际持久记录权威接收已核验的 `FactEvidence`，原子提交所有 `FactSetReceipt` 及整包引用，严格对齐请求、双身份、共同快照、版本、实际范围和调用号。调用号不同绑定冲突拒绝，重复可验证读取不能披露部分证据。缺少适用服务时维持关闭。 |
| G 授权与撤权 | `BLOCKED_G_EVIDENCE`（真实） | 当前实际 G1 代码可分别核验用户和应用范围；离线测试对两主体分别授权或撤权。没有过本轮真实身份及回执校验。 | G1 现有真实委托和每集合实际业务范围证明；读前授权，读后及证据落盘后重新核验撤销、期限和版本。G2/D3 相关对账作为外部依赖保留。 |
| B2→C2 切片兼容 | `BLOCKED_OWNER_INTERFACE`（需转换时） | 当前直接对接完整日期窗口、文本与日期维度；其边界、观察点和参数必须完全可核对。非全天窗口、其他参数类型及需要跨单位、粒度或时间角色转换时保留拒绝。 | 由专业计划与来源所有者共同定义受审核的日期/时区、类型化参数和转换映射。保持原 `MetricSlice` 和既有 C2 查询契约，未经确认不扩展转换语义。 |
| 本机 MySQL 实例归属 | `BLOCKED_DB_OWNERSHIP` | 两种回环地址均可达，IPv4 握手 MySQL 8.4.11。服务控制查询拒绝访问，无法确认归属或隔离边界。 | 环境所有者确认本机实例由本项目专用或明确隔离，给出批准的实例标识、事实 schema 和验证范围。 |
| MySQL 合法管理员与已有只读身份 | `BLOCKED_DB_ADMIN`、`BLOCKED_PERMISSION` | 本轮可见配置无已确认管理员或业务读取身份。现有登录配置元数据检查失败，Credential Manager 输出未发现项目标记。尚未认证、读回实例标签、目标库、实际 grants 或角色。 | 提供可复用的安全存储引用，先核实已有库与账号。管理员身份只用于获准的本机准备。业务读取身份限定目标 schema/视图的 SELECT，现有 C2 运行槽和回执的写身份另行核实。 |
| D/F 消费 | `CROSS_MODULE_CONSUMER_VERIFIED = NOT_RUN` | 本轮内部工作，旧公开接口保留，尚无可装配新事实回执的对端。 | 待 A/B/C 核心及真实证据稳定后再整理统一的受控任务、错误映射和对账材料。 |

本地业务库名 `Ontology_Demo_Database` 来自仓库样板声明，现场存在性和可复用性仍待授权读回。样板建库语句带 `IF NOT EXISTS`，后续建表与数据 INSERT 仍为一次性路径。存在同名库或表时不得重放。平台元数据迁移及种子应按各自所有者、版本和作用域显式校验。已经确认 `modules/ontologymodel/.env` 属 Git 忽略范围，未创建此文件或任何新凭据。后续使用既有 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD` 命名，通过批准的 Credential Manager 或忽略范围内的秘密配置提供，运行元数据写入边界独立。 [环境与权限核查](../06-execution-records/T04-04C-3B-R1_AB内装配与MySQL开发环境准备执行报告.md)

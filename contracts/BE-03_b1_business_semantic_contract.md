# BE-03｜B1 业务语义资产内部契约

适用于 BE-03 V1.0 的同进程调用；非 REST 协议、非正式 IRI / 版本 / RBAC 规范。B1 在平台元数据逻辑库独占专业表写权，原始 TTL 是模型内容权威。A 不访问 B1 表；后续可通过本契约读取候选记录，不得把候选或专业审核解释为正式发布。A6、A5、C2 与 B2.1 权威不变。

## 参数与服务

公开入口：`cognitive_platform.domains.b_cognition.b1_service.B1Service`；值类型和错误见同包 `b1_model`。`Model(domain, model)` 是 B1 范围，领域和逻辑模型一对一注册；`Version(model, version)` 指确切统一包版本。领域、模型、版本使用区分大小写的本地工程键，不接受通配、隐式最新版或缺省版本。`Member(name, content)` 是扁平 `.ttl` 成员名和 UTF-8 原始 `bytes`，按规范名排序后计算包 SHA-256（ASCII 名、NUL、8 字节大端长度、原始内容、32 字节成员摘要，连续拼接）。成员顺序变化不改变指纹；BOM、换行或其他原始字节变化会改变。相同成员名不允许仅大小写不同。

| 方法（首参数均为 `evidence`） | 数据返回与范围 |
|---|---|
| `register(key, label)` / `catalog(models)` | 登记、批量查显式 `Model`；单个选择器用于详情；目录范围不继承为版本范围。 |
| `import_package(key, members, targets=())` | `key/created/digest/validation`；目标为预先显式列出的不同权威领域精确版本。写入原子提交，失败返回本次逐层诊断；没有持久化失败样本或异常堆栈。相同版本同字节返回原验证记录，不重跑校验或修改审核、标注和引用；同版本异字节报冲突。 |
| `read_package(key)` / `browse(key)` | 前者返回技术候选状态、包摘要、成员 `(name, raw_bytes, sha256)`、校验和独立审核史；后者浏览命名类、声明属性、标签/说明、具名 domain/range、父类、有限 OWL restriction、显式关系以及 OPEN/导入提示。IRI 不要求跨版本唯一；既有语言标签和数据类型保留。 |
| `annotate(key, iri, name, aliases, description)` / `annotation_history(key, iri)` | 在指定版本的已有对象或属性上追加修订，不改 TTL；浏览同时返回原标签/说明、当前覆盖与不一致字段；没有跨版本继承。 |
| `search(versions, text=... / iri=...)` | 选其一：IRI 精确匹配，或 casefold 子串匹配 IRI、原名称、当前覆盖名称/别名。只返回授权版本内的权威命名 Class（不含已标注的外部占位），最多 100 条，有稳定数据库排序；选择器已含领域约束。 |
| `outgoing(source, targets=())` / `incoming(target, iri, sources=...)` | 正向返回源版本、源对象、关系、目标 IRI、状态和获准的绑定版本；反向仅返回固定目标版本且来源在确切授权列表内的已解析引用。正反查询均不扩大源/目标版本范围。 |
| `record_review(key, outcome)` | 追加独立 `APPROVED` / `REJECTED` / `CHANGES_REQUESTED` 记录；从同一次成功 G1 核验取得主体，持久化种类与主体摘要用于关联，不记录证据、原始身份或提供方异常；技术状态仍为候选。 |
| `rebuild_index(key)` | 验原 TTL 包与成员摘要后重跑基础解析和索引；不更新技术校验原记录、审核、标注和旧引用证据；历史外部关系与重算不一致时拒绝重绑，要求另行对照。 |

## 解析、引用与状态

- 默认上限：16 个成员、单件 512 KiB、整包 2 MiB、解析累计 20,000 条（重复三元组也消耗预算）、展开术语总量 8 MiB、独立进程时限 5 秒；可信装配只能收紧成员/字节/三元组/时间上限。索引 IRI 最长 1,024 UTF-8 字节、关系最多 20,000 条。禁止接收外部文件路径、URL 或请求指定解析器。
- RDFLib 在子进程从内存以 Turtle 解析，每件使用 `https://b1.invalid/<domain>/<model>/<member>` 固定逻辑基址。`owl:imports` 仅收录 IRI 提示，不解析、不自动装载本地或远程文档。包内成员独立地从已提交的内容解析，共同进入图。不是 OWL 推理服务，不把内部业务分类建成权威领域。
- 四级记录：`stage/status/applicable/validator/started/diagnostics`；未开始 `started=null`。L3 只实施声明类型冲突、非法属性端点等有限技术检查，版本标记不一致和供应链 `modelingStatus` 的 OPEN 信号单列。L4 没有可信装配为该确切版本提供的获准 Shape 时为 `NOT_APPLICABLE`；有 Shape 记录其摘要，缺引擎或不支持的扩展时阻断。无任意 SPARQL/JS/远程导入。已登记版本保持原验证快照，不随 Shape 配置变化静默重审。
- 跨域引用仅从真实 `owl:ObjectProperty` 上明确的具名 `rdfs:domain` / `rdfs:range` 提取：源是本包权威对象；目标未在本包定义为权威对象（含已标注外部占位）时，才尝试跨域匹配。不推断匿名 OWL 表达式或猜测同名对象。只查已授权的显式目标版本，唯一命中才固定到目标版本；空或多命中不绑定。目标新版及源包重导不会重绑。返回状态 `RESOLVED` / `AMBIGUOUS` / `UNRESOLVED`；正向查看若未获准查看已绑定目标或全部歧义候选，仅返回源 TTL 已知 IRI 与 `UNRESOLVED`，不泄露目标信息。

## G1 与持久化边界

`B1Service` 默认没有身份或策略提供方；每个公共用例都经 BE-02 `AccessControl.authorize`，无可信证据、策略、精确范围或任一必要主体授权即 `AuthorizationDenied`。调用者自建 `SecurityContext` 不可信。提供方只允许从可信进程装配注入，当前没有生产装配、业务 REST、角色矩阵或生产代理凭据。组合读一次性授权全部范围；导入与目标读分别核验动作，并要求两者为同一核验身份。每个 G1 请求最多 32 个精确选择器。

- `b1.model` 资源使用 `b1/model/<domain>/<model>`；动作 `b1.register`、`b1.read`。
- `b1.version` 资源使用 `b1/model/<domain>/<model>/version/<version>`；动作 `b1.import`、`b1.read`、`b1.annotate`、`b1.review`、`b1.rebuild`。这些是 BE-03 内部范围引用，不是生产 Scope Schema。
- G1 成功后，B1 再按领域、模型、版本解析数据库键，后续查询只用这些键；没有已验证范围不得运行广域查询。Repository 不是跨模块入口。可信装配者提供专用平台元数据连接工厂；无自动创建连接、库、表或迁移。MySQL 验证另需 L2。
- 业务错误 `B1Error.code` 为固定内部标识，例如 `MODEL_CONFLICT`、`VERSION_CONFLICT`、`NOT_FOUND`、`VALIDATION_FAILED`、`VALIDATION_BLOCKED`、`STORAGE_ERROR`、`SOURCE_INTEGRITY_ERROR`、`REBUILD_REQUIRES_RECONCILIATION`；只有校验问题带阶段诊断。不映射为 HTTP，不回显连接异常或凭据。

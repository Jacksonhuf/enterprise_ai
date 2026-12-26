# BE-05 A5 Mapping 内部契约

状态：BE05-D15 的最小工程契约。不是 REST API、A1/A6 契约或平台统一冻结 Schema。

## 权威与授权

A5 写入自己的候选配置、修订和普通来源/引用/依赖关联。`mapping_id` 只标识 A5 配置；删除或替换映射项通过提交新的完整候选实现，不删除历史快照。B1 仍负责 TTL 版本及语义，C1 仍负责资源和来源，C2 只消费经过授权的派生输入。关联只指向候选内已授权的 C1 资源，不复制 C1 血缘，不创建 A1 资产或 A6 生效状态。

调用传入不透明的身份 `evidence`，不能自报用户或代调用方。G1 复用现有 `AccessControl`，以 `a5.mapping` 为对象，检查 `a5.create`、`a5.revise`、`a5.read`、`a5.validate`、`a5.derive` 对 `a5/mapping/<id>` 及每个 `c1/resource/<id>` 的授权；委托调用的用户、Application/Agent 都须通过。G1 的普通直接用户模式沿用现有契约。B1/C1 服务分别使用同一证据独立执行自己的读授权；没有默认生产提供方。列表要求给出最多 32 个候选 ID，不能全库枚举；越权候选不会出现在结果中。

## 服务与版本

| 操作 | 输入 | 输出/不变量 |
|---|---|---|
| `validate` | ID + 候选 | 只读静态诊断，按映射项定位；依赖不可读或不兼容时失败 |
| `create` / `revise` | ID + 完整候选，修订另需 `expected_revision` | 返回不可变快照；重复 ID 或陈旧修订报冲突，修订同时检查旧、新资源授权 |
| `get` / `list` | ID + 可选历史修订 / 显式 ID 列表及 B1、资源或类型筛选 | 返回有权的候选快照和其普通关联；不返回连接凭据 |
| `derivation_input` | ID + 确切修订 | 需 `read` 与 `derive`；仅关系型，重新核验结构、B1 原成员摘要和确切版本，返回只读元数据及 TTL 原字节 |
| `get_formal_revision(evidence, mapping_id)` | ID | 在 `a5.read` 及关联资源授权下读取正式记录，含 `revision`、`generation`、`status` 和派生 `approval_ref`。未发布返回空，明确撤销保留 `REVOKED` 记录 |
| `get_effective_revision(evidence, mapping_id)` | ID | 只接受 `PUBLISHED`。未发布为 `FORMAL_REVISION_NOT_FOUND`，已撤销为 `FORMAL_REVISION_REVOKED`，读取故障独立报告 |
| `publish(evidence, mapping_id, revision, *, expected_generation)` | 确切已保存修订和预期正式代次 | 需 `a5.publish`。复核关联资源、B1 成员和确切结构，比较代次后显式发布。首次预期代次为 0 |
| `revoke(evidence, mapping_id, *, expected_generation)` | ID 和预期正式代次 | 需 `a5.revoke`。保留被撤销修订，推进代次并标记 `REVOKED` |

D01-A 将正式指针与保存指针分离。发布和撤销对 Mapping 及涉及的资源范围分别授权，委托调用仍检查双方主体。正式代次冲突返回 `WRITE_CONFLICT`。撤销后重新发布相同候选会生成不同的 `approval_ref`。正式状态读取只核对本域记录与其可见性，专业依赖在确切派生时复核。`get` 默认继续读最新保存修订，保存候选和 A5 发布均不激活 C2。

D01-B 受信进程内应用入口为 `PublishAndEnableService.execute(evidence, consent)`。可信意图提供方核实用户明确点击并绑定操作 ID、双身份（适用时）、确切候选及摘要、预期正式代次、C2 原指针及最后配置序号、有效期。保存或静态校验不会签发意图。`publish` 的可选 `operation_id` 由编排传入，发布事务核对 A5 操作记录的主体、Mapping、修订、正式代次及摘要，并在更新正式指针的同一事务标记已发布。

`get_status(evidence, operation_id)` 只向同一可信主体及受托应用返回受权结果。按 A5 已提交发布、C2 实际指针及确切候选证据读回，区分 `NOT_PUBLISHED`、`PUBLISHED_NOT_ENABLED`、`ENABLED` 和 `STATE_UNKNOWN`。`finished` 表示操作记录已结束，`failure_code` 保留执行错误，`read_error` 区分读回故障。同一操作再次提交仅对账，无自动重试、接管或回退。正式发布与 C2 事务独立，允许已发布未启用窗口。

一个候选绑定 B1 `(domain, model, version, digest)`，记录包成员名及摘要；术语定位使用包级绝对 IRI，不推断多成员术语的文件归属。C1 绑定 `resource_id/source_id` 及两者的修订。历史读取重新检查可见性，但不会把当前结构伪装成历史结构；创建/修订/派生要求依赖结构完全匹配。结构指纹由来源、定位、修订和归一列清单计算。`static_status=PASSED` 只表示静态验证，对运行就绪无含义。

`StructureReader.read(evidence, ref)` 是 A5 的可信只读输入 Port，不是 C1 新接口。当前 C1 的关系资源公开定位/注释及修订，不提供可验证的列类型清单。结构提供方必须从独立获批的非敏感快照提供列名及 `string/integer/decimal/boolean/date/dateTime/time/unsupported` 分类；A5 核对 C1 授权、定位、种类、修订后才采用。缺失或不匹配拒绝，不从注释猜字段类型，也不自动查询业务库。生产提供方和真实 C1 登记均未接入。

关系型只接受结构化 `CLASS`、`DATA_PROPERTY`、`OBJECT_PROPERTY`。类声明非空候选键、互不重叠的 IRI 模板；数据属性支持原类型或显式整数 `0/1` 到布尔、可选受限等值筛选、跳过 NULL；对象属性声明端点、桥接资源和两侧与端点键一一对应的等值连接，同一来源/库内运行。术语种类和命名 domain/range/父类以 B1 公共索引为准。本期不支持复杂 OWL 约束推理。初版 `PROPERTY_GRAPH` 保存已有图资源引用、来源清单标识、摘要、格式版本及兼容声明；不解析清单、不生成图映射项、不加载 Neo4j。

**P4-3 已确认增量**　[图明细契约](A5_graph_workbench_provider.md)在候选内引入可选 graph，记录一个获准图资源和一个语义谓词的两端 IRI、标签和有序键，物理关系、方向、字段归属、批次及清单摘要。新工作台写入时与旧 graph_import 互斥，禁止关系型 items。缺 graph 时不序列化新增字段，保留既有摘要与内部导入路径。旧清单在新工作台只读。发布继续使用 A5 正式代次，操作 PUBLISH_GRAPH 不接入 C2。C1 获权后单独核验实际切片，A5 不执行图查询或加载。

## 持久化

显式迁移 `scripts/migrations/a5/001_create_a5_mapping.sql` 只建 `a5_mapping`（当前修订指针）和 `a5_mapping_revision`（按 ID 和修订唯一的 JSON 快照）。映射项、关联、审查说明、可信调用主体和结构指纹随快照一并保存。事务内先创建/比较并更新指针，再插入快照；任一步失败回滚。没有跨模块外键、启动迁移或快照 UPDATE/DELETE。JSON 表结构是本期内部存储选择，不是平台资产 Schema。

增量迁移 `scripts/migrations/a5/002_add_a5_release.sql` 建立 `a5_mapping_formal`，通过本域外键引用确切候选。每个 Mapping 保存一条当前正式记录。首次发布靠唯一键处理并发，之后通过代次比较更新。迁移不回填、不自动发布历史草稿。正式发布记录与 C2 本地激活指针独立提交。

`scripts/migrations/a5/003_add_a5_publish_operation.sql` 增加 A5 自有的操作记录。唯一操作 ID 确保只有一个执行者取得认领，后续查询按 ID 对账。它保存非秘密的请求绑定、主体摘要和发布／结束标记。实际运行状态由 C2 公开读口提供。

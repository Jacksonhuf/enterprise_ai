# BE-05 A5 候选 Mapping 内部契约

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

一个候选绑定 B1 `(domain, model, version, digest)`，记录包成员名及摘要；术语定位使用包级绝对 IRI，不推断多成员术语的文件归属。C1 绑定 `resource_id/source_id` 及两者的修订。历史读取重新检查可见性，但不会把当前结构伪装成历史结构；创建/修订/派生要求依赖结构完全匹配。结构指纹由来源、定位、修订和归一列清单计算。`static_status=PASSED` 只表示静态验证，对运行就绪无含义。

`StructureReader.read(evidence, ref)` 是 A5 的可信只读输入 Port，不是 C1 新接口。当前 C1 的关系资源公开定位/注释及修订，不提供可验证的列类型清单。结构提供方必须从独立获批的非敏感快照提供列名及 `string/integer/decimal/boolean/date/dateTime/time/unsupported` 分类；A5 核对 C1 授权、定位、种类、修订后才采用。缺失或不匹配拒绝，不从注释猜字段类型，也不自动查询业务库。生产提供方和真实 C1 登记均未接入。

关系型只接受结构化 `CLASS`、`DATA_PROPERTY`、`OBJECT_PROPERTY`。类声明非空候选键、互不重叠的 IRI 模板；数据属性支持原类型或显式整数 `0/1` 到布尔、可选受限等值筛选、跳过 NULL；对象属性声明端点、桥接资源和两侧与端点键一一对应的等值连接，同一来源/库内运行。术语种类和命名 domain/range/父类以 B1 公共索引为准。本期不支持复杂 OWL 约束推理。`PROPERTY_GRAPH` 保存已有图资源引用、来源清单标识、摘要、格式版本及兼容声明；不解析清单、不生成图映射项、不加载 Neo4j。

## 持久化

显式迁移 `scripts/migrations/a5/001_create_a5_mapping.sql` 只建 `a5_mapping`（当前修订指针）和 `a5_mapping_revision`（按 ID 和修订唯一的 JSON 快照）。映射项、关联、审查说明、可信调用主体和结构指纹随快照一并保存。事务内先创建/比较并更新指针，再插入快照；任一步失败回滚。没有跨模块外键、启动迁移或快照 UPDATE/DELETE。JSON 表结构是本期内部存储选择，不是平台资产 Schema。

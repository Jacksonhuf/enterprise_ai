# T04-05C B1 精确包审核与 A5 最小 Mapping 审批材料

2026-12-12（Asia/Shanghai） · 本机开发平台 · 待用户及专业负责人审阅

建议先审阅 B1 精确包（AP-01），在取得可核验的专业审核后单独决定本机 A6 生效（AP-02）。班次 Mapping 的只读校验通过；进入正式发布前须补齐 A5 对 B1/A6 的门禁。AP-03、AP-04 分别授权。以下各项均未获本轮授权。 [执行报告](../06-execution-records/T04-05C_B1专业审核与A5最小Mapping发布前验证执行报告.md)

## 1. AP-01 审核对象和业务范围

| 项目 | 只读核对结果 |
| --- | --- |
| 精确版本及 A1 绑定 | `supply-chain/supply-chain@1.2.0`，`ce642777c51940fba9c8327f066ab6e2`。本机版本目录只返回 `1.2.0`，V1.1 是仓库差异基线。 |
| 包 SHA-256 | `00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b` |
| TTL 成员 SHA-256 | `b6eb64dd188ea771f868e604fd70d7a6a18847cceb4ed9b4fd442451a4355952`。本机 owning service 返回的唯一成员与发布文件逐字节一致。 |
| 审核与生命周期 | `CANDIDATE`，审核记录 0，A6 历史为空。该绑定没有可用的旧版有效指针。 |
| 技术状态 | L1 包名、编码、限制和摘要，L2 RDFLib/7.6.0 的受限 Turtle 解析，L3 B1 OWL profile 检查及建索引均 `PASSED`。L4 无获准 SHACL 形状，`NOT_APPLICABLE`。L3 可记录开放建模项，不能代替专业判断。 |

实际 RDF 差异为 1315 → 1494 个三元组，增 196、删 17；类 28 → 40、对象属性 54 → 76、数据属性 132 → 163。原 28 个类、54 个对象属性和 132 个数据属性按原类型保留 IRI。下表用 `sc:` 表示 `urn:enterprise-cognitive-platform:supply-chain#`。 [V1.1 TTL](../../../backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl) · [V1.2.0 TTL](../../../scripts/initialization/supply_chain/package/ontology/B1_supply_chain_ontology_v1.2.0.ttl) · [初始化设计](../../../scripts/initialization/supply_chain/T04_ABC基础数据与B知识资产初始化需求及详细设计_v1.0.md)

| 审核面 | 精确差异与需确认影响 |
| --- | --- |
| 物料身份与角色 | `sc:FinishedItem` 保留原 `sc:CoreBusinessEntity` 父类，另继承 `sc:Item`。`sc:ComponentItem` 继承 `sc:Item`，两者没有互斥声明。`sc:item_id/item_description/item_category` 的 domain 由 `FinishedItem` 提升到 `Item`，依靠这些属性推断成品的查询需要显式角色条件。`sc:Item` 与 `sc:ComponentItem` 在此包没有到 `CoreBusinessEntity` 的子类路径。若专业方要求所有物料随核心实体发现，须在新版本明确继承关系。 |
| 引用范围与 BOM | `sc:inventory_item_ref/parent_item/child_item/alt_item_ref` 的 range 从 `owl:Thing` 收窄到 `Item`。确认既有但本轮无法获权盘点的关系映射是否依赖宽范围。新增 `Item → has_bom_header → BOMHeader → contains_bom_line → BOMLevel → has_line_alternative → AlternativeItem`，保留 `bom_ref`、`bom_id` 既有断言。头、行和版本识别，替代适用范围和禁止循环由专业规则及映射落实。 |
| 供货和认证 | 新增 `PurchaseOrder`、`ItemSupplier`、`QualityCertification`。`qualification_supplier`、`qualification_item` 跨接资格与供方/物料，`certification_for` 指向资格。`Supplier.active_pos` 仍标记 `OPEN_EXTERNAL_ENTITY`、range 为 `owl:Thing`，旧备注称没有 `PurchaseOrder` 核心类，而此包已声明该类。不能据此把“当前有效采购单”视为已解决关联；如需启用，须确认是否限定 `PurchaseOrder` 及何谓有效，再审新包。 |
| 合同和适用范围 | `CustomerContract` 通过 `contract_customer` 和 `contract_item` 关联客户/物料，原 `ContractTerms` 保留。包内有日期、状态和范围的通用声明，未绑定完整的条款/例外策略。合同缺失、替代许可与质量证据的组合仍由专业规则确认，适用范围和有效期应对照业务数据与映射。 |
| 单位、时间与指标边界 | 原 `sc:unit` 仍是 `CustomerOrder` 的字符串属性，新增 `item_base_unit` 与 `fact_unit` 分担不同用途。`observed_at` 为 `xsd:dateTime`，`valid_from`、`valid_to_exclusive` 和 `due_date` 为日期。原 `actual_delivery_date` 仍在 `ATPCommitment`。`OTDResult`、`metric_value`、`result_time_role` 只是结果对象/字段定义，不确认 OTD 的分母、承诺选择或日期口径。包内未见当前业务类的类型化实例、OWL imports 或新增 SWRL 规则。 |
| 班次语义 | V1.1 和 V1.2.0 均有 `ShiftDef`，继承 `ValueObject`。`shift_name` 都是 `ShiftDef` 的函数型数据属性，range `xsd:string`，来源说明 `WorkCenter.capacity_model.shifts.shift_name`。本轮仅审批准备班次身份及名称。 |

本机精确版本的 B1 出向记录仍有 `active_pos`、`capacity_snapshot`、`inventory_snapshot` 三条 `UNRESOLVED`；索引另记录 9 个 `MODELING_OPEN` 标记，其中也包含这三条。未验证这些引用的其他消费者，班次名称候选不依赖它们。推荐专业负责人决定是否接受**带已知开放项的本机开发语义包**。若要求采购单或两项快照本轮形成正式闭环，或所有物料必须继承核心实体，保留此版候选并另批 TTL 修订，重新核验新摘要。A6 生效按整个包执行，没有“只让班次术语生效”的现有能力；限定使用范围要靠后续获准消费和 Mapping 范围。其余 B2/B3 41 项、指标与规则口径、图发布和团队上线不在本次审核范围。 [原专业兼容评审](../../../scripts/initialization/supply_chain/ontology/REVIEW.md)

审核主体应由供应链语义专业负责人确认。服务操作 `b1.review` 必须授权精确版本，审批证据需绑定具名真实审核人和对应 Application/Agent、版本/包摘要、审核修订与时间。R1 的 DEV_ONLY 测试策略和 A1 初始开发责任归属均不足以确认这个专业主体。`B1Service.record_review` 将授权上下文主体的哈希与 `APPROVED`、`REJECTED` 或 `CHANGES_REQUESTED` 追加到审核历史。调用本身无请求幂等键；不确定写入是否成功时，先读回最新审核，避免重放。后续如由其他审阅者独立审阅，应提供上述 V1.2.0 TTL、V1.1 TTL、[发布 manifest](../../../scripts/initialization/supply_chain/package/manifest.json)、[REVIEW.md](../../../scripts/initialization/supply_chain/ontology/REVIEW.md) 和本差异表，不提供本机安全配置。

## 2. AP-02 本机生效及撤回

`B1LifecycleAdapter.read_approval` 要求精确包、适用校验通过、最新审核为 `APPROVED`，并由受信 `ReviewerAuthorizationVerifier` 针对版本、摘要、审核修订和审核时点给出 `ALLOW` 及可追溯引用。本机只读验证当前返回 `B1_APPROVAL_REQUIRED`。先确定获准历史审核证据来源；现有预生产 `MySQLReviewEvidence` 是历史适配参考，读取 B1 私表并检查批准文件有效期、操作者和应用，本机不把该临时路径或 DEV_ONLY 证据冒充专业批准。

通过 `LifecycleService.activate` 生效时，授权应覆盖 `a6.activate`、A1 资产和专业包范围、`a123.read`、`b1.read`。以真实事件重新读取当前修订，本轮空历史时为 0。激活追加含精确包、审核修订/证明、操作者、原因、请求 ID 的事件；同一旧修订竞争只有一个写入，重试先查历史，`request_id` 在当前表上不是唯一幂等键。精确读取/比较可以看到候选包，跟随最新有效版本的消费者仍要复核审核证据和其特定兼容证明。目录仅有 `1.2.0`，不推断无外部精确引用或其他使用方。

回退使用 A6 `deactivate` 追加 `INACTIVE` 事件。仅当另一个版本已经存在且其审核、范围和消费兼容性重新获证，方可显式激活该版本；不能以仓库 V1.1 文件当作可用回退指针。本轮没有查询到该绑定下可回切的正式旧版。变更最新审核或证据会使新消费失败关闭，历史包和事件应留存。

## 3. AP-03 最小 A5 Mapping 候选

提议标识 `t04-work-center-shift-name`（`PROPOSED`）。实际 Mapping ID、草稿修订和发布代未知，先由获权 A5 目录精确查询和去重，若发现同内容或已有 ID，则优先复用。当前没有可信 A5 持久查询连接，不能判断库中有无同类 Mapping。唯一读源为 `t04-facts-mysql@1` 的 `t04-facts-work-center-shifts@1`，`cognitive_platform_data.work_center_shifts`，`HELD`。C1 原生指纹 `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b`，A5 绑定摘要 `37ecf0428a9f03eba3b645d236467b6f137db081614bb07c304ad4e3e31dde1f`。候选模型规范化 SHA-256 `97a81510f84b387899e392d1140b0a34de65ad7318e697ada5eb2a2370b0d931`。

```json
{
  "name": "T04 ShiftDef name preflight",
  "kind": "RELATIONAL",
  "b1": {"domain": "supply-chain", "model": "supply-chain", "version": "1.2.0", "digest": "00da577501d1257507d3da63dc73b76bf600723d8a977459924b92223d66fc9b"},
  "resources": [{"source_id": "t04-facts-mysql", "source_revision": 1, "resource_id": "t04-facts-work-center-shifts", "revision": 1}],
  "items": [
    {"kind": "CLASS", "item_id": "shift", "iri": "urn:enterprise-cognitive-platform:supply-chain#ShiftDef", "resource_id": "t04-facts-work-center-shifts", "keys": ["shift_id"], "template": "https://example.invalid/t04/supply-chain/ShiftDef/{shift_id}"},
    {"kind": "DATA_PROPERTY", "item_id": "shift-name", "subject": "shift", "iri": "urn:enterprise-cognitive-platform:supply-chain#shift_name", "column": "shift_name", "datatype": "string", "conversion": "IDENTITY"}
  ]
}
```

未展示的可选字段沿用 `Candidate` 模型默认值。模板取该发布包 `production-and-capacity.tables.work_center_shifts` 的现有候选声明。`shift_id` 为获证主键，类型 `varchar(50)`；`shift_name varchar(30) NOT NULL` 直接绑定 `xsd:string`。发布包原分组列有 `record_key` 和 `fact_center_key`，本候选仅按实际 TTL 使用 `shift_name`，不取 `wc_id`、时段或 JSON。模板中的 `example.invalid` 是本机演示身份，AP-03 须确认是否保留；批准其他 IRI 命名空间时重算候选摘要并评估已有引用。 [候选映射清单](../../../scripts/initialization/supply_chain/package/mappings/catalog.json)

**发布前阻塞 `BLOCKED_IMPLEMENTATION`。** `A5Service.publish` 检查 `a5.publish` 权限、B1 精确包、C1 结构和发布代 CAS，但未证实 B1 审核或 A6 `EFFECTIVE`。现有隔离 `test_formal_release_is_independent_of_saved_revisions` 的 B1 仓储返回空审核仍可发布，这是实际缺口。组合 `PublishAndEnableService._run` 先发布，后准备 C2；C2 拒绝会留下 `PUBLISHED_NOT_ENABLED`，不能补上前一道发布门禁。

推荐经下一任务批准，为 A5 正式发布入口接入获权的 A1/A6 公开预检，在更新发布指针前核对 A1 绑定、A6 当前 `EFFECTIVE`、精确版本与摘要及可核验最新审核；同样覆盖组合链、重试和冲突。另一方案只在新发布编排前校验，同时收回所有可以直达原 `A5Service.publish` 的运行权限；如仍存在可授权直达路径，此方案不成立。只读候选校验可继续复用。后续登记须有 A5 owning Repository 连接及精确 `a5.read/validate/create/revise` 权限，对实际修订重读比对。业务审批与 `a5.publish` 授权分开，现行专门的 A5 专业审核记录未见已装配实现。发布应以明确的候选摘要、修订和实际 `expected_generation` 绑定批准，避免把授权动作或 `approval_ref` 当成审核本身。若失败，查现有指针再决定撤销，或重新发布仍获证的原修订并生成新代；当前未能核实任何可回退的班次 Mapping。

## 4. AP-04 Ontop 准入与独立预期

后续 `PublicDependencies.observe` 先要求 A6 有效，再校验正式 Mapping、B1 成员和审核证明、结构摘要、C1 单来源与资源可用性引用、受信凭据引用。本轮实测从真实 A6 状态拒绝为 `ASSET_INACTIVE`，未进入派生。AP-04 仍缺本机 C1 readiness、C2 运行仓储及权限、受信部署绑定和范围证明、确认及审计回执。应复用 `t04r1_facts_ro` 的精确 SELECT 范围，经批准后安全注入 Ontop；不得使用管理账号或直连 SQL 代替语义查询。

独立获权 SQL 对账为 5 行、5 个唯一班次键 `SHIFT-WC-N1`、`SHIFT-WC-N2`、`SHIFT-WC-N3`、`SHIFT-WC-S1`、`SHIFT-WC-S2`。按 `shift_id` 排序的 `[shift_id,shift_name]` 对，以 UTF-8、带终止换行的规范 JSON 计算名称和键联合 SHA-256 `a1e881baaecc31cd87bb85f7059c34f4aa826aa7d402e4e19932672e025c9776`。后续获准的受控读取应在明示覆盖五键的本地范围下验证实际 `ShiftDef` 实例 IRI 与 `shift_name`。窄范围请求需用相应子集预期，并实测越权、撤销和过期。此处没有生成 OBDA、运行 Ontop 查询或改动运行指针。

后续受权执行顺序为派生 `PREPARED`、部署私有不可变候选、验证 `VALIDATED`、持有有效绑定/范围证明后以批准的确认、预期当前引用和审计回执激活 `ACTIVE`。若新候选失败，旧指针仅在现行依赖、范围和组件状态仍有效时保留。已变更或撤销的旧配置不能当作可用回退；先恢复获准依赖，再重新派生、验证、激活。

## 5. 决定记录

| 编号 | 待明确确认 | 推荐与影响 |
| --- | --- | --- |
| AP-01 | 指定 B1 专业负责人，是否批准审核上述精确包，并接受本机开发范围、关系收窄及列出的开放项。 | 建议先审精确包并记录开放项处理决策；若要求收敛 `active_pos`/快照或核心实体继承，保留候选并另立修订任务。 |
| AP-02 | 审核通过后，是否批准该摘要在本机开发 A6 生效。 | 取得精确审核与历史授权证明、确认本地依赖和授权后逐步执行。生效作用于完整版本，影响跟随最新版的获权消费。无已知旧有效版本可直接回切。 |
| AP-03 | 是否授权班次候选正式登记，并在独立审核和门禁通过后发布；确认使用示例 IRI 模板还是批准正式命名空间。 | 优先保留本机单来源/两项映射，查重。发布授权在 A6 与 A5 门禁就绪后单独确认。 |
| AP-04 | 是否授权随后在本机派生、验证并按实际回执激活 Ontop。 | 先验证 C1 readiness、范围证明、回执和旧指针。只有前置齐备才进入本地语义读取；团队联调与发布仍独立。 |

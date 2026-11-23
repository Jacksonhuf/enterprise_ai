# BE-09 S0 只读核验

2026-11-23（北京时间）。执行依据为 BE-09 V1.1 §3–5、根 AGENTS、业务 V1.2 CAP-001—007 和 DEC-004/005/037、产品 V1.1、技术 V0.3 A-API、T-ARCH-07、G-SEC、ENG-INT、修订登记与技术交接。设计方向已确认。接口表达采用本次最小内部契约。

S0 分支 `master` 跟踪 `origin/master`，HEAD `6cb8a7e90a7aef839b94361312322dcb0b4298ec`。未跟踪文件仅为负责人已有的 [BE-09 V1.1](../BE-09_a4_asset_discovery_and_context_backend.md)。未发现 A4 源码、BE-09 同名交付文件或进一步的 BE-08 签收/BE-09 复用清单/BE-10 实现（MISSING）。S0 未运行测试或接触真实环境。此报告在授权 S1 写入。

| 权威 | 现场公开入口、权限及版本 | 结论 |
|---|---|---|
| A1/A2/A3 | `a123_service.py` 的 `get_asset(evidence, asset_id)` 和 `list_assets(evidence, asset_ids, *, kind, business_domain, cognition_category, technical_type, tag)`。最多 32 个预知 ID，整批 `a123.read` / `a123.asset` / `a1/asset/<id>`。返回独立快照、元数据、责任修订；无枚举或分页。Owner 原始主体需单独展示授权。现有 BE-06 单元/契约/真库测试。 | 已知范围 EXISTS/USABLE，安全枚举 MISSING。ADAPT 到可信范围提供方、授权后排序及分页。 |
| C1 | `a123_sources.py` 支持 `C1_RESOURCE` 注册绑定，`C1Service.get_resource` 有资源读取约束及元数据修订。未见首期 C1 的 A6 专业生效适配或可信资源可用状态，亦未核验任何真实登记。 | NEEDS_ADAPTER，DEFER 至条件齐备。A5 Mapping 登记亦留给其适配阶段。 |
| A5 | `a5_service.py` 的 `get`、`list` 为专业 Mapping 读取，需 `a5.read` 及所含专业范围。未发现普通资产边读取权威或数据模型。 | 普通一跳读 MISSING，ADD A4 窄读取约定，当前返回未取得。 |
| A6 | `LifecycleService.get_lifecycle(evidence, asset_id)` 要求 `a6.read` 与 A1 绑定读取，返回当前事件或无事件，含事件修订、有效状态以及绑定专业版本、摘要和审核引用。`resolve_effective` 另需 `a6.resolve`、专业审核、精确兼容依赖。BE-07 有状态、漂移及消费负测。 | EXISTS/USABLE。KEEP 事件读取，兼容度保留专业权威。 |
| B1 | `B1Service.catalog` / `b1.model` 与 `read_package` / `b1.version` 均有独立显式 `b1.read` 范围；后者返回确切版本、包摘要、技术结果、成员、审核。`B1LifecycleAdapter.read_approval` 现已核对最新审核及审核时授权引用，后者正式提供方仍缺。BE-03/07 已有包读取及审批负测。 | EXISTS/USABLE（合成审核提供方可离线验证）。ADAPT 精确版本和有界摘要，响应仅白名单字段。 |
| BE-08 | `ExactCompatibility.proof_ref` 可独立查确切依赖和版本的证明；仍需可信注册表和可信依赖候选。`IntegrationService.execute` 为执行路径，`EvidenceWriter` 为追加接口；无可独立获取授权依赖或读取已有证据的公开入口。 | 证明查询 NEEDS_ADAPTER，受权依赖/证据读取 MISSING。缺提供方时 `NOT_READY`。 |
| BE-02/G1 | `AccessControl.authorize(evidence, AccessRequest)` 认证可信来源，逐个校验 User 及委托 Application/Agent 的相同动作/资源/范围。默认拒绝，无可列举授权范围的公开方法。BE-02 单元/契约验证默认拒绝与双身份；目前只有 `main.py` 健康路由。 | 安全契约 EXISTS/USABLE，正式 G1/可信 HTTP 装配/审核时证明及安全范围枚举 MISSING。 |

历史旁证来自 BE-01—08 报告。BE-06 历史签收。BE-07 最新离线记录为 37 项专项、69 项安全、261 项通过及 5 项跳过。BE-08 S1 为 60 项专项、69 项安全、321 项通过及 5 项跳过。BE-08 S2 报告及隔离回执记载 `BE08_MYSQL_REAL` 与 `BE08_RUNTIME_EVIDENCE_MYSQL` 为 PASSED、待专项签收；C2、兼容和授权均用测试提供方。真实 G1、Ontop、完整 C1→A5→C2 仍为 BLOCKED / NOT_RUN。本次 S0 仅核验上述报告及源码。

## S1 文件与验证计划

- 在 `domains/a_assets/a4_model.py`、`a4_service.py`、`a4_rest.py` 实现只读聚合及 REST，在 `main.py` 仅挂载路由。输入为可信不透明调用证据及有界筛选/级别，输出为安全投影、确切版本和脱敏错误。A4 不拥有上游写入权；无 A4 表、缓存或迁移。
- Discover 以可信调用范围中至多 32 个已授权 A1 稳定 ID 为输入，前置范围过滤后按 ID 锚点分页，页上限 20。字段、版本和可见性用实际 A123/A6/B1 接口验证。通过已挂载但默认关闭的 REST 路由验证负测、8 条一跳上限和 64 KiB 响应上限。合成提供方放在 `test_be09_*.py`。
- 在 `contracts/BE-09_a4_discovery_context_contract.md` 固化最小调用契约，运行 BE-09、BE-02、BE-01—08 离线回归，逐项归档 AC 与待办。将超范围接入的申请与隔离 MySQL 计划统一归档。

## 专项申请边界

安全枚举优先由正式 G1 权限范围入口提供，若只能提供范围表达式，再单独批准 `a123_service.py` / `a123_mysql.py` 的范围约束读取。禁止无范围全量扫描。A5 普通关联需其权威先确定公开、已授权、有界的一跳读；A4 S1 不新增关联存储。BE-08 后续只在 C2/权限/证据读取条件具备后补独立只读入口。正式 HTTP 装配与真实 G1、MySQL 预检和验证另批。S0 完成后立即开展 S1。

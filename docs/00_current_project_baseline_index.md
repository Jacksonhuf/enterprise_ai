# 企业认知与认知服务平台——当前有效项目设计基线索引
> **文件名**：`00_current_project_baseline_index.md`  
> **发布日期**：2026-11-12  
> **状态**：CURRENT_BASELINE_INDEX（本轮正式文件集入口）  
> **使用原则**：本索引只指定各范围最新权威文件，不复制其完整内容，也不把OPEN/PROPOSED/CANDIDATE/DEFERRED升级为CONFIRMED。

> 工程任务入口　[认知资产工作台 V0.14 · 三组分工、原型、开发说明与 Codex 提示词](07-optimization/asset-workbench/README.md)。属于专项需求与联调资料，不变更下表权威顺序或契约状态。

## 1. 当前有效文件集（后续窗口/Codex优先读取）

| 文件 | 当前有效版本 | 权威范围 | 状态 | 主要依赖 |
|---|---|---|---|---|
| `./docs/01-business-design/01_platform_blueprint_v1.2.md` | V1.2 | 正式业务定位和A—G总体业务蓝图 | CURRENT_FORMAL_BASELINE | 能力目录V1.2；决策日志V1.2；03架构V0.3 |
| `./docs/01-business-design/01_capability_catalog_v1.2.md` | V1.2 | A—G、24项二级能力、CAP-001—035与B专业类别 | CURRENT_FORMAL_BASELINE | 业务蓝图V1.2；决策日志V1.2 |
| `./docs/01-business-design/01_decision_log_v1.2.md` | V1.2 | 第一阶段DEC-001—037历史与当前业务决策有效性 | CURRENT_FORMAL_BASELINE | 业务蓝图V1.2；第三阶段技术决策V0.3 |
| `./docs/02-product-design/02_platform_product_design_v1.1.md` | V1.1 | 四个工作空间、角色、页面、流程、产品功能与MVP边界 | CURRENT_FORMAL_BASELINE | 第一阶段V1.2；修订登记V0.3；技术架构V0.3 |
| `./docs/06-handoffs/H03_architecture_handoff_v1.1.md` | H03 V1.1 | 第二阶段产品→第三阶段技术架构交接 | CURRENT_HANDOFF | 产品V1.1；业务V1.2；技术架构V0.3 |
| `./docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md` | V0.3 | 当前总体技术架构（已确认条目为有效设计） | CURRENT_REFERENCE_BASELINE | 前序业务V1.2／产品V1.1；第三阶段技术决策V0.3 |
| `./docs/05-engineering/03_platform_technical_decision_and_engineering_reference_v0.3.md` | V0.3 | 技术决策、演进、DEV-REFERENCE、PoC与OPEN | CURRENT_REFERENCE_BASELINE | 总体架构V0.3；修订登记V0.3 |
| `./docs/06-handoffs/03_technical_architecture_handoff_v0.3.md` | V0.3 | 第三阶段技术→详细设计、工程实施、Codex交接 | CURRENT_HANDOFF | 最新业务、产品、架构、修订和工程参考 |

技术 V0.3 含 2026-12-13 T04 第 15 章增量，范围及独立验证状态见修订登记。[技术架构](./03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [修订登记](./03-architecture/03_baseline_revision_guide_v0.3.md)。

## 2. 权威与读取顺序

1. **第一阶段业务权威**：先读`01_platform_blueprint_v1.2.md`、`01_capability_catalog_v1.2.md`、`01_decision_log_v1.2.md`。保留原业务定义、24项二级能力、CAP与DEC历史。
2. **第二阶段产品权威**：再读`02_platform_product_design_v1.1.md`；按需读`H03_architecture_handoff_v1.1.md`了解产品→技术原交接与ARCH-GATE回收。
3. **第三阶段技术权威**：读`03_platform_technical_architecture_consolidated_v0.3.md`，已确认架构优先；技术来源、未冻结Schema、实例、历史替代、OPEN和PoC看`03_platform_technical_decision_and_engineering_reference_v0.3.md`。
4. **工程交接**：`03_technical_architecture_handoff_v0.3.md`是第三阶段技术→详细设计及Codex开发入口；与H03职责不同。
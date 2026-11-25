# BE-09 A4 验收与交接

2026-11-23（北京时间）。**BE-09 离线交付 PARTIAL。** Discover、三层 Context、B1 确切包聚合和最小 REST 已实现。离线用实际公开 A123/A6/B1/BE-02 服务验证，S2 和 S3 保留各自的实际未运行状态。

## 阶段及验收状态

| 阶段 | 结果 |
|---|---|
| S0 | 已核验设计、现场接口、历史结果、文件和 Git，已归档并直接进入 S1。 [S0 核验](BE-09_s0_readonly_inventory_20261123.md) |
| S1 | BE-09 58 通过，BE-02 安全 69 通过。AC-01/03/04 为 PARTIAL，AC-02/05/06/07/08 为 PASSED（离线）。 [S1 命令、退出码及 AC 矩阵](BE-09_s1_offline_execution_report_20261123.md) |
| S2 | NOT_RUN，候选隔离实例、UUID、DDL、账号范围、夹具与回滚已提交审批。 [G2-DB 专项申请](BE-09_s2_db_approval_request_20261123.md) |
| S3 | BLOCKED / NOT_RUN。正式 G1 未交付。所需身份、授权枚举、证据来源及审核协作见专项申请。 |
| S4 | BE-08 60 通过。全量受影响离线回归 379 通过、0 失败、5 跳过。BE-10 未就绪。 [S4 影响回归](BE-09_s4_affected_regression_report_20261123.md) |

| 必须单列状态 | 本次结论 |
|---|---|
| `BE09_DISCOVER_OFFLINE` | PARTIAL。合成受权范围下的分页、筛选、治理视图及信息隐藏通过。真实安全枚举及更大授权范围接口待交付。 |
| `BE09_SUMMARY_OFFLINE` | PASSED。A1/A2/A3/A6 与 Owner 独立授权已用实际服务合成验证。 |
| `BE09_STANDARD_B1_OFFLINE` | PASSED。B1 确切版本与模型摘要、审核漂移及专业权限已用实际服务合成验证。STANDARD 的 A5 普通关联子项为 PARTIAL，使用测试提供方通过。 |
| `BE09_EXECUTION_CONTEXT_OFFLINE` | PARTIAL。只读精确证明查询与合成授权证据通过。真实依赖及已有证据读取入口缺失，默认 `NOT_READY`。 |
| `BE09_AUTH_CONTRACT_OFFLINE` | PASSED。BE-02 双身份、角色与范围负测及默认关闭验证通过。 |
| `BE09_REGRESSION` | PASSED。受影响离线回归无失败。 |
| `BE09_MYSQL_REAL` | NOT_RUN。独立 G2-DB 审批待确认。 |
| `BE09_G1_REAL` | BLOCKED / NOT_RUN。`G1_EXTERNAL_DELIVERY=NOT_RECEIVED`。 |
| `BE09_BE08_BE10_REGRESSION` | PARTIAL。BE-08 离线通过，BE-10 与真实组件未运行。 |
| `ABC_BACKEND_E2E` | NOT_RUN。独立总体验收。 |

## 文件与变更

| 文件 | 变更 |
|---|---|
| [`a4_model.py`](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py) | 新增级别、筛选、有界响应参数及只读提供方接口。 |
| [`a4_service.py`](../../../backend/src/cognitive_platform/domains/a_assets/a4_service.py) | 新增 A4 聚合、授权及版本复核、可选关联与证据裁剪。 |
| [`a4_rest.py`](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py) | 新增 Discover 与 Get Context HTTP 路由及脱敏响应，可信装配默认关闭。 |
| [`main.py`](../../../backend/src/cognitive_platform/main.py) | 两行路由导入和挂载。 |
| [`test_be09_a4_service.py`](../../../backend/tests/unit/test_be09_a4_service.py) | 新增查询、数量、预算和开启条件单元测试。 |
| [`test_be09_a4_contract.py`](../../../backend/tests/contract/test_be09_a4_contract.py) | 新增实际服务离线组合、REST 集成及权限/版本负测。 |
| [BE-09 A4 契约](../../../contracts/BE-09_a4_discovery_context_contract.md) | 新增入参、输出、分页、动作和只读提供方约定。 |
| 本报告及上述 S0、S1、S2 申请、S4 报告 | 新增事实、运行证据、门禁和交接。 |

`master`，基线 HEAD `6cb8a7e90a7aef839b94361312322dcb0b4298ec`。跟踪差异仅为 `main.py` 追加两行，其余为白名单内的新文件，原有 BE-09 V1.1 说明书保留。Git diff 空白检查退出 0。现有 Starlette TestClient 弃用警告保留。已确认架构和正式基线无需修订。正式部署装配及待补公开入口以各权威交付为前置条件。

下游持有 `asset_id`、A6 生命周期修订及 B1 精确包版本。已授权的 A4 观察适用于资产选择和上下文读取。实际执行时由执行路径复核权限、资源范围及精确依赖。

# BE-10 最终验收报告

2026-11-23，北京时间。**BE-10 整体 PARTIAL。** C2 控制面、OBDA 及运行接口已交付，离线回归通过。真实隔离 MySQL 持久化和真实 Ontop 组件结果通过。本次真实组件采用合成事实和权威替身，正式跨模块链由对应团队交付后共同验收。

分支 `master`，HEAD `6cb8a7e90a7aef839b94361312322dcb0b4298ec`。新增项均属于 BE-10 白名单。Git 跟踪差异仍为现场已有的 BE-09 `main.py` 两行修改，暂存区为空。现场已有的未跟踪任务书、BE-09 实现、测试和报告均保留。 [S0 核验](BE-10_s0_readonly_inventory_20261123.md)

## 运行、授权与回退

A5 修订内容和 B1 包是派生输入。C1 来源、资源、结构、可用性和 A6 的正式生命周期与审核进入同一配置指纹。生成器 `c2-obda-1` 按 A5 类型编译 MySQL 源断言与 RDF 目标断言，产物包括 OBDA、合并 TTL 和明确映射项。发布后配置物理内容为不可变修订。控制面只有在候选验证、可信 A5 用户确认、依赖复核、可用范围证明及 G2 回执齐备时，通过预期当前指针完成切换。候选失败时原有效指针保持可用；权威撤销或正式版本漂移触发失效。查询固定实例，校验 G1 的双身份、范围、实际配置和结果一致性，返回调用关联、源引用、配置版本与受限 RDF 结果。 [提供方契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

GATE-DB、GATE-CREDENTIAL、GATE-ONTOP 已在专项隔离范围执行。MySQL 8.4.11 的真实回滚、并发修订和读回通过。Ontop 5.5.0（Apache 2.0）、Connector/J 26.10.0 实际验证并查询合成关系数据。五条固定查询结果一致，生成 SQL 证实主体、目标和聚合范围下推。坏候选验证退出 1，原实例仍可查询。专项结束已停止该实例并锁定三个新账号，保留新建隔离库和脱敏回执。再次解锁或清除对象需对应专项授权。 [S2 实测与回执](BE-10_s2_ontop_poc_report_20261123.md)

当前 C2 入口为同进程 Provider，装配要求正式 A5/C1、G1/G2、D2/D3、A4/BE-08 提供方。组件健康与 C2 指针试验使用不同证据链。跨模块读取缺少统一一致性租约，查询和激活前后复核，真实竞态与生产超时、JDBC 取消、容量阈值留待联测。G2 回执与 C2 提交事务分别确认，实际生效以已提交指针为准。GATE-G1-REAL 待正式 G1 合同和测试身份后申请；共享装配若需跨模块改动，以精确文件范围申请。 [S3 协作责任](BE-10_s3_cross_module_integration_report_20261123.md)

## BE10-AC-01—22

| 编号 | 状态 | 证据或缺口 |
|---|---|---|
| AC-01 | PASSED | 实际公开 A5/B1/C1/A6 服务与合成授权存储测试；C2 自有表与模型。 |
| AC-02 | PASSED | 稳定快照、成员重排、相同产物摘要和真 Ontop 可加载工件。 |
| AC-03 | PARTIAL | 真实 validate 和 ASK 通过，离线验证不自动激活；正式依赖和用户确认链待同场景。 |
| AC-04 | PARTIAL | 确切确认、布尔伪造及预期指针负测通过；A5 用户确认提供方待交付。 |
| AC-05 | PASSED | 激活前后重新读取、漂移和并发负测通过。 |
| AC-06 | PARTIAL | 离线失败切换保持同版本 last-good，真实坏候选不影响现有端点。正式确认和真实 C2 指针端到端待验。 |
| AC-07 | PASSED | 控制面离线验证 B1、A5、C1、A6 漂移后的拒绝、重新准备与不跨版本使用。 |
| AC-08 | PARTIAL | 资产/资源停用和授权撤销负测通过。G1 真实撤销待联调。 |
| AC-09 | PASSED | 5.5.0 在真实 MySQL 固定隔离数据完成类、属性、关系和计数查询。 |
| AC-10 | PASSED | 隔离固定结果与独立读回一致，实际实例、配置、OBDA 与 TTL 摘要可核对。 |
| AC-11 | PASSED | 受控 Provider、额外字段及任意查询拒绝；真实 D2 消费另见 AC-17。 |
| AC-12 | BLOCKED | 真实 G1 双身份及授权接口待交付。 |
| AC-13 | PARTIAL | 真 Ontop 的固定范围确实下推至 SQL；正式 G1 范围联调待交付。 |
| AC-14 | PARTIAL | 应用传输时限、字节、行数和分页负测通过；实测 LIMIT 有效，生产 JDBC 超时/取消未验证。 |
| AC-15 | PASSED | 加载、访问、凭据、权限、证据错配和超限故障覆盖，返回受控错误。 |
| AC-16 | PASSED | 离线当前与精确历史证明、错配、过期、撤销及实例变更验证。 |
| AC-17 | BLOCKED | 真实 D2 消费者、D3 执行证据及 D 负责人签认待交付。 |
| AC-18 | BLOCKED | G2 公开事件及持久读回待交付；离线回执错配和故障保护通过。 |
| AC-19 | BLOCKED | A4、BE-08 只读消费者接线及真实测试待交付。 |
| AC-20 | PARTIAL | BE-01—09 受影响离线回归通过；ABC 独立端到端尚未执行。 |
| AC-21 | PASSED | 公开接口、模块依赖、安全测试和脱敏回执审查。 |
| AC-22 | PASSED | 提供方契约、迁移、合成 PoC 与真实隔离执行器、分阶段报告和验收矩阵齐备。 |

## 证据汇总

| 状态项 | 状态 |
|---|---|
| `C2_CONTROL_PLANE` / `C2_OBDA_GENERATION` / `C2_RUNTIME_QUERY_OFFLINE` | PASSED（离线 L1/L2） |
| `C2_DB_REAL` | PASSED（隔离仓储事务及读回） |
| `POC-ONTOP-01` | PARTIAL。实组件与真实固定事实已通过。正式依赖贯通和 A5 显式激活同场景待验。 |
| `G1_EXTERNAL_DELIVERY` / `G1_C2_REAL_INTEGRATION` / `G2_C2_EVENT_INTEGRATION` | BLOCKED |
| `D2_C2_REAL_INTEGRATION` / `A4_C2_PROOF_READ` / `BE08_C2_PROOF_READ` | BLOCKED |
| `BE10_E2E` / `ABC_BACKEND_E2E` | BLOCKED / NOT_RUN |
| `BE01_09_REGRESSION` | PASSED（离线） |

离线 L1/L2 为 51 项通过。后端全量离线为 412 项通过、6 项门禁真库跳过；BE-02/08/09 集中 187 项通过，另有 BE-04 脚本 18 项通过。GATE-DB 真实集成 1 项单独通过。L3 真实组件部分通过，L4 正式联合和 L5 真实端到端尚待模块共同验收。命令、真实退出码和环境见 [S1](BE-10_s1_offline_execution_report_20261123.md)、[S2](BE-10_s2_ontop_poc_report_20261123.md) 与 [S4](BE-10_s4_affected_regression_report_20261123.md)。

## 本次新增文件

- `backend/src/cognitive_platform/domains/c_resources/` 下的 `c2_model.py`、`c2_dependencies.py`、`c2_obda.py`、`c2_service.py`、`c2_query.py`、`c2_ontop.py`、`c2_mysql.py`，实现派生、状态、适配和查询。
- `backend/tests/unit/test_be10_c2_runtime.py`、`backend/tests/contract/test_be10_c2_contract.py`、`backend/tests/integration/test_be10_c2_mysql.py`，分别覆盖隔离控制/运行、公开契约与实库仓储。
- `contracts/BE-10_c2_runtime_provider_contract.md` 和 `scripts/migrations/c2/001_create_c2_runtime.sql`。
- `scripts/poc/be10/` 下的 `README.md`、`run.py`、`isolated_run.py`、`fixture.sql`、`ontop.properties.example`。
- `docs/development/reports/` 下的 BE-10 S0、S1、S2、S3、S4 报告、本报告、专项授权申请及隔离 JSON 回执。

正式设计基线仍以原文档为准。详细字段、查询能力矩阵、生产选型和配置证明继续按项目决策流程确认。

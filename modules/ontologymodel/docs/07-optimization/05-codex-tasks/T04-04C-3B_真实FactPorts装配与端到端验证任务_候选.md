# T04-04C-3B 真实 FactPorts 装配与端到端验证任务候选

CANDIDATE，等待用户审批。由 C-3 的 `BLOCKED_FACT_PORTS` 导出，仅覆盖 A/B/C 内部适配和获准的真实验证。D/E/F/G 作为外部依赖。范围、环境、权限和副作用分别按所有者签认，生产默认仍关闭该入口。 [C-3 阻塞台账](../02-impact-analysis/T04-04C-3_真实组件验证结果与阻塞台账.md)

## 可独立审批的最小增量

| 项 | 输入与输出 | 文件白名单候选 | 责任与依赖 |
| --- | --- | --- | --- |
| 内部装配 | 复用现有 `FactRequest`、`FactApproval`、`FactRead`、`FactReceipt`，实现内部 `FactPorts.resolve/read/record`。只对已批准宿主显式注入，任何依赖不全时入口保持不可用。 | `backend/src/cognitive_platform/domains/c_resources/c2_fact_ports.py`（新增内部适配）、`backend/src/cognitive_platform/abc_provider.py`（可选注入，保持既有默认行为）、`backend/tests/contract/test_t04_c2_fact_ports.py`（新增契约验证）。 | A5/C1/B2 通过已授权专业服务或已有拥有方明确支持的读接口供给版本、来源与已审核计划。数据方提供已存在的不可变批次、每集合完整范围清单和核验方式。G 提供真实双身份范围及撤销，认可回执接口的唯一性和原子性。 |
| 现场联验 | 分别验证现有受控读取和 C-2 新能力。运行正常与失配或拒绝路径，与数据方独立预期、D3/G2 回执核对。 | 默认复用已批准的现有入口与工具。仅新增 `docs/07-optimization/06-execution-records/T04-04C-3B_真实FactPorts装配与端到端验证执行报告.md`。确需测试代码时单独批准 `backend/tests/integration/test_t04_c2_real_fact_ports.py`，现有目标校验后才可运行。 | A/B/C、数据方、G 与部署共同确认既有隔离阶段、凭据引用、配置指针和可执行范围。D/F 负责提供现存入口、支持集、历史或当前只读证据对照及可用身份。 |

A5 唯一 Mapping 权威，C1 唯一资源登记权威，B2 管正式定义和已审计划，C2 拥有受控访问。禁止适配器直接读跨域仓储或表。内部装配缺已有受信证据接口、受控表达或原子持久回执时，停在对应接缝，提交该拥有方的最小接口提案。C-3B 白名单不含 A5/C1/B2 专业定义文件、D/E/F/G、部署配置或数据库 Schema。任何新增正式契约或访问动作均需另行批准。

## 最小承诺与失败行为

1. `resolve` 验证精确计划、请求关联系统摘要及用户/App 委托，核对 A5 发布代、正式 Mapping 摘要、C1 来源/资源修订、B1/A6 依赖与当前 ACTIVE 配置。范围证明来自拥有方现存数据快照，包含批次、共同观察、有效窗口、捕获时点、每集合授权/业务键/单位/粒度/时间角色、唯一键覆盖/内容摘要及终页依据。独立保留源签发与读取生成的证明。
2. `read` 通过已签认的现有受控 Ontop 绑定执行有界读取，用同一快照和各自键口径独立分页。实际配置、装载摘要、读时间、实读范围和终态需可核验。若旧 LIST/COUNT 无法表达每集合投影和批次，须先批准一个内部有界查询形状；保留旧接口。禁止自由查询语言、直接业务 SQL 旁路和客户端自造清单。
3. `record` 委托已批准的实际记录方，原子绑定请求、双主体、ACTIVE、共同观察、所有集合证据及整包引用，并验证调用号重放。没有现存适用的原子及持久记录能力时保留 `BLOCKED_G_EVIDENCE`。仅在读取和回执校验成立且最终授权、发布代、资源与部署复核后返回。失败不自动回退、降级为旧查询或披露部分结果。
4. 回退撤下本轮获准注入，保留旧 COUNT/LIST 与既有仍有效的配置。若现场禁止任何写入型运行副作用，限健康、元数据、授权读证，业务执行保持 `NOT_RUN`。真实执行如涉及 C2 运行槽事务、D3/G2 或 F 会话证据持久化，须由环境和权限所有者明确准许现有隔离阶段内的实际副作用。

## 验收与可复现入口

- 在模块现有 `.venv` 运行 `python -B -m pytest -p no:cacheprovider -q backend/tests/unit/test_t04_c2_fact_evidence.py backend/tests/contract/test_t04_c2_verified_facts.py backend/tests/contract/test_t04_c2_result_evidence.py backend/tests/contract/test_t04_c2_fact_ports.py`。最后一个文件为批准后新增。覆盖快照失配、客户端伪造清单、错版/跨源、跨页缺失、单主体权限不足、撤权、限时失败和回执失败。无真实接线只登记离线通过。
- 阶段所有者先提供现成只读配置引用、MySQL 实际权限、Ontop 健康/装载摘要、C2 ACTIVE 和现有 G 测试委托。模式及引用都获批后，用稳定的现有 C2 受控入口验旧 LIST/COUNT。若当前环境核实等同历史演示夹具才采用 COUNT=4；其他数据由所有者给独立基准。A06 只比已确认快照，固定 DEMO 的独立对照为 140/20，错误联接 360 拒绝，另测一组不同键结构。
- 旧 F/D 在现有发布资产和会话、授权及副作用明确后从 `POST /api/v1/agent-chat/{session_id}` 或阶段认可的现有受信调用开始。D 使用 `/internal/v1/assets/context`、`/internal/v1/references/validate`、`/internal/v1/executions`，使用获准身份读 `/internal/v1/executions/{execution_id}/evidence`，对齐 D3 回执、C2 call/config/scope/result digest 及 G2 接收状态。用已有撤权或无权身份验证拒绝。此流程只计旧消费者，除非 D/G 公开入口已经签认并实际消费新集合契约。历史脚本涉及创建/删除临时令牌和状态变更，当前候选不引用为直接执行命令。
- 报告留存实际版本、脱敏引用、命令、固定范围、真实查询与回执对账、拒绝状态。不采集完整权限清单、连接秘密或未获准事实。缺实际端点/权限/来源/G 能力时分别写 `BLOCKED_ENV`、`BLOCKED_PERMISSION`、`BLOCKED_SOURCE_EVIDENCE`、`BLOCKED_G_EVIDENCE` 或 `BLOCKED_FACT_PORTS`。D/F 尚为 `LEGACY_CONTRACT_ONLY` 时新消费者和 E2E 保持 `NOT_RUN`。

需签认 O-B03 正式口径、O-B04 旧与新消费者契约及对账、O-B05 来源启用和失败策略、O-B06 共同观察、覆盖与原子回执。各项保持 OPEN。

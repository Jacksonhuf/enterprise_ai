# ISSUE-001 · A/B/C/D/E/F/G 端到端联调测试（目标态）

> **收件人**：Jacksonhuf（F/G 侧）
> **提出方**：D/E（`ontoexec`）
> **日期**：2026-11-28
> **状态**：待评审（等 F/G 与 A/B/C 三方确认后转正式 Issue）
> **关联**：`ontoexec/FG_INTEGRATION.md`、`contracts/api/fg-ae-v0.3.json`、`docs/development/fg-ae-contracts.md`

## 需要你确认的三件事

| # | 事项 | 我们要的答复 |
|---|---|---|
| 1 | **目标态：F / E 不直连 A / B / C，全部经 D 代理** | 同意 / 不同意 / 有条件同意 |
| 2 | `fg-ae-v0.3.json` 里 FGX-03（assets/discover）、FGX-04（assets/context）的提供方，从「Python A」改为「Python D 代理」 | 同意改契约，还是保留 A 直连 |
| 3 | B2 业务定义的下发格式与时间 | 能给可执行定义 JSON 的日期；给不了就确认「过渡期由 D 内置、标 `source:internal`」 |

## 一句话

我们按「场景—发散问答—设计验收」三类设计了 137 条可执行用例（4 个场景 + 56 个真人问法 + 77 条设计验收），
目标不是证明接口能调通，而是证明**本体真的参与理解、数据是真的、结论有凭据、业务人员看得懂**。
本文件是给 F/G 侧的联调口径说明，附完整用例与判定标准。

---

| 项 | 内容 |
|---|---|
| 状态 | 待三方评审（Draft for review） |
| 提出 | D/E（ontoexec） |
| 关联 | `ontoexec/FG_INTEGRATION.md`、`contracts/api/fg-ae-v0.3.json`、`docs/development/fg-ae-contracts.md` |
| 前置 | 目标态架构确认：**F / E 不直连 A / B / C，全部经 D 代理** |
| 代码基线 | `main` @ `ded4838` |

---

## 1. 为什么要做这个测试

不是为了"接口能调通"，而是为了证明四件业务上的事。每件都可以被验证，也可以被证伪。

| # | 要证明的事 | 如果没做到，说明 |
|---|---|---|
| 1 | **Agent 真的懂业务，不是懂 SQL** | 本体（B1）没被用起来，只剩表名和列名 |
| 2 | **用的是业务真实数据，不是编的** | 数据链路断在 Mock 或固定夹具上 |
| 3 | **Agent 能自己发现、分析、解决问题** | 退化成"问答+算数工具" |
| 4 | **每个结论都有凭据，业务人员看得懂、事后查得到** | 决策不可追溯，等于不可用 |

第 4 条是这次测试的重心：**不懂代码的人也能看懂 Agent 做了什么、为什么这么做、能不能复核。**

---

## 2. 目标态架构前提

```
用户 ──► F（应用）──► D（唯一认知入口）──► A4 / A5 / B2 / C2 ──► C1
              └────► E（固定服务）──► D（逐步）
G1/G2 ◄──► D（鉴权、审计）
```

**红线（本次测试必须验证的三条）：**

| 红线 | 验证方式 |
|---|---|
| R1 · F / E 不得直连 A / B / C | 抓包 + 代码审计：F 只出现对 D、E 的出向调用 |
| R2 · D 是唯一认知入口，五类适配器是唯一出口 | D1/D2/D3 代码不得出现直连 A/B/C 的 client |
| R3 · 每次取数都落在证据里 | 任一结论都能反查到具体表、字段、版本、时间点 |

> 与现状的差异：现有 `fg-ae-v0.3.json` 中 FGX-03/04 的提供方是「Python A」，目标态应改为「Python D 代理」。
> 这条契约变更需要 A/B/C 与 F/G 共同确认；未确认前按 §11-① 的过渡方案执行。

---

## 3. 四条能力级目标与可测判据

### 3.1 目标一：本体真的参与理解

| 判据 | 测量方式 | 通过线 |
|---|---|---|
| 1a 业务术语能被映射到本体类 | 用户用业务说法提问，F 展示"我理解成哪些本体概念" | 至少命中 2 个正确类（如 `sc:CustomerOrder`、`sc:FinishedItem`） |
| 1b 关系被用来推理，而不是查表拼接 | 图查询返回路径中带关系名（`triggers` / `contains` / `executed_at`） | 路径完整、关系名可见 |
| 1c 证据记录本体使用情况 | 证据里 `ontology.used.classes/properties/relations` 非空 | 三项目标均非空 |

### 3.2 目标二：真实业务数据

| 判据 | 测量方式 | 通过线 |
|---|---|---|
| 2a 数值与库一致 | 同一指标分别由 D 计算、由直接 SQL 计算 | 完全一致（含单位与精度） |
| 2b 数据时点可交代 | 证据 `data_snapshot.as_of` | 非空且能对上数据批次 |
| 2c 空数据不冒充有数据 | 查不存在的单号 | 返回 `EMPTY`，不得返回 0 或编造 |

### 3.3 目标三：发现—分析—解决闭环

| 判据 | 测量方式 | 通过线 |
|---|---|---|
| 3a 能主动发现问题 | 给一句"最近有什么风险"，Agent 输出问题清单 | 至少命中 2 个真实异常（在途延迟、产能超负荷） |
| 3b 能做根因拆分 | 缺口类问题能拆到 BOM 子件 / 供应商 / 产能 | 原因链 ≥ 2 层 |
| 3c 能给出可执行方案 | 至少 2 个候选方案，各带代价与风险 | 方案可比、可选、有落库动作 |

### 3.4 目标四：证据链与可解释

| 判据 | 测量方式 | 通过线 |
|---|---|---|
| 4a 五段话齐全 | 结论页展开"依据" | 做了什么 / 用了什么数据 / 依据什么 / 结论 / 怎么复核，五段都在 |
| 4b 无代码术语 | 人工审阅结论页 | 不出现表名、字段名、SQL、JSON 键名 |
| 4c 可追溯 | 凭 `execution_id` 或 `evidence_id` 反查 | 3 秒内返回完整证据 |
| 4d 可复现 | 重放同一请求 | `result_digest` 一致 |
| 4e 可审计 | G2 收到事件并可按人/应用/轮次反查 | 事件含 tenant / actor / application / turn / execution |

---

## 4. 角色与交付物矩阵

| 模块 | 本次要交付 | 谁 |
|---|---|---|
| **A**（资产） | A4 HTTP 化的资产上下文、A5 Mapping 查询 | A/B/C |
| **B**（定义） | B2 可执行定义（公式/阈值/单位/版本）、B3 经验只读通道 | A/B/C |
| **C**（数据） | C2 HTTP 语义查询（返回本体属性名）、C1 数据快照 | A/B/C |
| **D**（执行） | 五类能力、六项校验、证据（含 reference_chain、human_summary）、代理 A4/A5/B2 | 我们 |
| **E**（服务） | 场景服务（加急插单/数量上调/物料延迟/产能瓶颈） | 我们 |
| **F**（应用） | 组任务、消费本体、渲染五段话、会话与轮次 | F/G |
| **G**（治理） | G1 introspect + check（含 scope）、G2 审计、G4 状态 | F/G |

---

## 5. 测试用例

> 数据基线：下游 `create-database.sql`（25 张表 / 172 行），验证时点 **2026-04-02**。
> 主数据：`SO1001`(FG_A100, 180 件)、`SO1002`(FG_A100, 200→350)、`SO1003`(FG_B200, 120)、`SO1004`(FG_C300, 90)；
> `COMP_CHIP_X1` 在途 `2026-04-07`（Delayed）；`WC_SMT_01` 日产能 14.4h。

### 5.1 本体理解（3 条）

| ID | 场景 | Given | When | Then（可核对） |
|---|---|---|---|---|
| **E2E-01** | 术语映射 | 已发布应用绑定 `asset:supplychain.customer_order` | 问「SO1002 加急插单能插进去吗」 | F 展示理解结果含 `sc:CustomerOrder`、`sc:FinishedItem`、`sc:Inventory` 至少 2 个；`ontology.used.classes` 非空 |
| **E2E-02** | 关系推理 | 同上 | 问「这张单牵扯哪些物料、工序、工作中心」 | 图路径 `CustomerOrder -triggers→ ProductionOrder -contains→ Operation -executed_at→ WorkCenter`，关系名在证据里可见 |
| **E2E-03** | 定义来源 | B2 定义已下发（或过渡期用 `source:"internal"` 标注） | 问「MOQ 是多少」 | 回答带规则编号 `B2.3-RULE-009` 与阈值原文；证据 `based_on` 指向该规则 |

### 5.2 真实数据（3 条）

| ID | 场景 | Given | When | Then |
|---|---|---|---|---|
| **E2E-04** | 指标一致 | 库存表可用 | 问「FG_A100 在 PLANT1 还有多少可用」 | 结果 `20`（现货 40 − 占用 20），与直接 SQL 一致；`data_snapshot.as_of` 非空 |
| **E2E-05** | 规则判定 | 订单 SO1002 数量 350 | 问「加到 350 够不够」 | 缺口 `276.6`（按 BOM 展开），带 BOM 子件级明细；不得只给一个总数 |
| **E2E-06** | 空数据不编造 | — | 问「SO9999 还有多少可用」 | 返回 `EMPTY`，文案为"没有符合条件的记录"，**不得**返回 0 或虚构 |

### 5.3 发现问题（3 条）

| ID | 场景 | Given | When | Then |
|---|---|---|---|---|
| **E2E-07** | 在途延迟 | `inventory_inbound` 中 `COMP_CHIP_X1` 状态 `Delayed`，ETA `2026-04-07` | 问「最近有哪些供应风险」 | 命中该物料，说明"预计到货晚于需求日"，给出影响订单 |
| **E2E-08** | 产能超负荷 | `WC_SMT_01` 日产能 14.4h，负荷 20h | 问「这周哪里排不进」 | 命中该工作中心，给出负荷率与超出工时 |
| **E2E-09** | 问题清单可执行 | 上述两个异常存在 | 问「按影响排序」 | 输出可点击的问题清单，每条可展开到证据 |

### 5.4 分析问题（2 条）

| ID | 场景 | Given | When | Then |
|---|---|---|---|---|
| **E2E-10** | 缺口根因 | SO1002 加到 350 | 问「为什么缺口这么大」 | 原因链 ≥ 2 层：成品可用不足 → BOM 子件缺口 → 某供应商提前期长；每层带数据引用 |
| **E2E-11** | 交期可行性 | SO1001 | 问「能不能 4 月 10 日交」 | 结论 `不可承诺`，缺口 160，最早完工 `2026-04-10`；E 服务 4 次 D 执行、4 份证据 |

### 5.5 解决问题（3 条）

| ID | 场景 | Given | When | Then |
|---|---|---|---|---|
| **E2E-12** | 方案比选 | E2E-11 的结论 | 问「怎么办」 | 给出 ≥2 个候选：加班 / 替代料 / 延后；每个带代价、风险、置信度 |
| **E2E-13** | 方案可执行 | 选定其中一个 | 点「采用这个方案」 | 产生动作记录（写 `atp_commitments` 或决策记录），带 `execution_id` |
| **E2E-14** | 决策留痕 | 采用后 | 查审计 | G2 事件含 tenant / actor / application / turn / execution / 方案 id |

### 5.6 可解释与追溯（3 条）

| ID | 场景 | Given | When | Then |
|---|---|---|---|---|
| **E2E-15** | 五段话 | 任一结论 | 点开「依据」 | 做了什么 / 用了什么数据 / 依据什么 / 结论 / 怎么复核，五段齐全，**且不含表名、字段名、SQL、JSON 键名** |
| **E2E-16** | 追溯 | 拿到 `execution_id` | 调 `GET /internal/v1/executions/{id}/evidence` | 返回完整证据：步骤、版本引用链、摘要、下游表与本体类 |
| **E2E-17** | 复现 | 同一请求 | 重放 | `result_digest` 与原次一致；`execution_id` 不同 |

### 5.7 权限与边界（4 条）

| ID | 场景 | Given | When | Then |
|---|---|---|---|---|
| **E2E-18** | 行级收窄 | 角色 `warehouse`，scope 仅 PLANT1 | 问 PLANT2 的库存 | 返回空或仅 PLANT1，**且由 C2 层执行范围**，不是只在 D 拦截 |
| **E2E-19** | 越权拒绝 | 未授权资产 | 直接调 `POST /internal/v1/executions` | `AUTHORIZATION_DENIED`，无执行记录 |
| **E2E-20** | 撤权后重放 | 先执行成功，再撤销该服务授权 | 重放同一请求 | 拒绝，且说明"授权已撤销" |
| **E2E-21** | 失败可重试 | 下游 C2 不可达 | 发起执行 | `EXECUTION_ERROR`，`retryable=true`，带 request_id |

---

## 6. 证据链规范（本次核心交付）

### 6.1 面向业务人员的"五段话"

结论页必须能展开以下五段，且**不出现代码术语**：

| 段 | 字段 | 示例 |
|---|---|---|
| 我做了什么 | `human_summary.did` | 「按你的要求检查了订单 SO1002 把数量加到 350 后是否还来得及」 |
| 用了哪些数据 | `human_summary.data_used[]` | 「库存表（现货 40 件、已占用 20 件），数据截至 2026-04-02」 |
| 依据是什么 | `human_summary.based_on[]` | 「规则 MOQ 限制：数量不得低于最小起订量 100 件」 |
| 结论是什么 | `human_summary.conclusion` | 「缺口 276.6 件，需要补料或延期」 |
| 怎么复核 | `human_summary.verify` | 「证据编号 evd_xxx，重跑一次结果应完全相同」 |

### 6.2 证据 JSON 增补字段

```json
{
  "evidence_id": "evd_...",
  "execution_id": "exe_...",
  "ontology": {
    "used": {
      "classes": ["sc:CustomerOrder", "sc:Inventory"],
      "properties": ["sc:order_id", "sc:available_qty"],
      "relations": ["sc:orders", "sc:requires"]
    }
  },
  "reference_chain": {
    "asset": {"id": "asset:supplychain.customer_order", "version": "1.2.0"},
    "definition": {"id": "B2.3-RULE-009", "version": "v1", "source": "B2"},
    "mapping": {"revision": "map_v3", "source": "A5"},
    "config": {"id": "cfg_v7", "source": "C2"},
    "service": {"id": "svc.scenario.rush-insert", "version": "1.0.0"},
    "release": {"id": "release_...", "source": "F"},
    "turn": {"id": "turn_..."}
  },
  "human_summary": { "did": "...", "data_used": [], "based_on": [], "conclusion": {}, "verify": {} },
  "result_digest": "sha256:..."
}
```

> 任一段取不到时，写 `null` 并在 `missing[]` 里说明原因，**不得省略字段**。

---

## 7. 非功能用例

| ID | 项 | 判据 |
|---|---|---|
| **E2E-22** | 幂等 | 同 `Idempotency-Key` 重复提交，返回同一结果；输入变化返回 `409 IDEMPOTENCY_CONFLICT` |
| **E2E-23** | 取消 | 执行中取消 → 受理；已完成取消 → 返回明确"已结束" |
| **E2E-24** | 恢复 | 进程重启后，未完成记录不得静默重跑；无法确认时标 `FAILED` 且 `retryable=false` |
| **E2E-25** | 超时 | 下游超时返回 `EXECUTION_ERROR`，不返回半截数据冒充成功 |
| **E2E-26** | 截断 | 结果达 limit → `PARTIAL` + `partial_reason`，不得静默截断 |

---

## 8. 测试环境与数据准备

| 项 | 说明 |
|---|---|
| 环境 | 单机，D/E `uvicorn app.fg_api:app --port 8033`；F/G `cognara-dev --demo --cognitive-url http://127.0.0.1:8033`；A/B/C 各自服务 |
| 数据 | 用仓库内 `ontoexec/data/upstream_src/create-database.sql` 建库；不手工改数，保证可重建 |
| 时点 | 全链路统一 `2026-04-02`，避免"今天几号"影响判定 |
| 开关 | `DE_FG_DOWNSTREAM=integrated`；`DE_C2_MODE=http`、`DE_G1_MODE=http` 指向真实 A/B/C 与 G |
| 隔离 | 每次用例新目录 + 新库；不读开发者本地 `platform.db` |

---

## 9. 通过判据（DoD）

全部满足才算通过：

- [ ] 21 条功能用例 + 5 条非功能用例全绿，**逐条留证据**
- [ ] 三条红线（R1/R2/R3）有抓包或代码审计证据
- [ ] 每条结论都能产出"五段话"，且经**非技术同事盲测**能说出：结论是什么、依据是什么、怎么复核
- [ ] 任一结论可凭编号反查，3 秒内返回；重放摘要一致率 100%
- [ ] G2 审计可按人/应用/轮次反查，无缺字段
- [ ] 权限用例覆盖"由 C2 执行 scope"，不是只在 D 判断

**盲测方法**：找一位不写代码的同事，只看结论页，回答三个问题：①这单能不能按期交？②为什么？③如果错了怎么查？三问全对才算过。

---

## 10. 依赖与缺口（按阻塞程度）

| 优先级 | 缺口 | 归属 | 影响用例 |
|---|---|---|---|
| P0 | B2 可执行定义（公式/阈值/单位/版本）未交付 | A/B/C | E2E-03、E2E-05、E2E-10 |
| P0 | C2 仍是进程内 Provider，无 HTTP、返回 RDF 而非业务属性 | A/B/C | E2E-04、E2E-15、E2E-18 |
| P0 | A4 未 HTTP 化；我们仍用本地 `assets.json` | A/B/C + 我们 | E2E-01、E2E-02 |
| P0 | A5 Mapping 不可查（属性↔列↔修订） | A/B/C | E2E-04、E2E-18 |
| P0 | scope 格式未定，C2 无法执行行级范围 | G1 + C2 | E2E-18 |
| P1 | 契约 FGX-03/04 提供方需从 A 改为 D 代理 | 三方 | R1、E2E-01 |
| P1 | 现有 D 存储 SQLite，MySQL 未切 | 我们 | E2E-16、E2E-17 |

**过渡方案（未确认前可先跑）**：保留现有路由，在 D 的响应与证据里加 `proxied_by: "D"`、`source: "A4|A5|B2|C2"`；契约暂不改，等三方签字后统一。

---

## 11. 里程碑

| Gate | 内容 | 出口条件 |
|---|---|---|
| **G0** | 三方确认目标态（F 不直连 A）与契约变更 | 会议纪要 + 契约 PR |
| **G1** | D 侧代理与适配器就绪（A4/A5/B2/C2） | E2E-01/02/04 绿 |
| **G2** | A/B/C 交付 B2 定义、C2 HTTP、A5 查询 | E2E-03/05/18 绿 |
| **G3** | 发现—分析—解决闭环 | E2E-07~14 绿 |
| **G4** | 证据链与非技术盲测 | E2E-15~17 + 盲测通过 |
| **G5** | 非功能与审计 | E2E-22~26 绿 |

---

## 12. 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| B2 定义迟迟不交 | 我们继续"代管定义"，评审时被指越权 | 每条定义标 `source:"internal"`，并列入每周对账 |
| C2 改造周期长 | 数据链路仍走 Mock，测试说服力不足 | 先做 BE-10 Profile 适配 60% 常见查询，其余明确拒绝 |
| F 不接受"只经 D" | 目标态落不了地 | 过渡方案先跑，用证据链价值说服 |
| 数据量太小（172 行） | 测不出性能与真实复杂度 | 声明本次只验证正确性与可解释性，性能另立专项 |

---

## 附录 A · 本次涉及的接口

| 方向 | 接口 | 提供方 |
|---|---|---|
| F → D | `POST /internal/v1/assets/discover` | D（代理 A4） |
| F → D | `POST /internal/v1/assets/context` | D（代理 A4） |
| F → D | `POST /internal/v1/references/validate` | D（代理 A4/A5/B2） |
| F → D | `POST /internal/v1/executions` | D |
| F → D | `GET /internal/v1/executions/{id}/evidence` | D |
| F → E | `POST /internal/v1/services/discover` | E |
| F → E | `POST /internal/v1/service-executions` | E（内部再调 D） |
| D → A4 | `POST /a4/v1/asset-context` | A |
| D → A5 | `GET /a5/v1/mappings` | A |
| D → B2 | 定义下发（格式待定） | B |
| D → C2 | `POST /c2/v1/semantic-query` | C |
| D → G1 | `identity/introspect`、`authorization/check` | G |
| D → G2 | `POST /internal/v1/audit-events` | G |

## 附录 B · 一条用例的证据样例（E2E-11 交期可行性）

```json
{
  "execution_id": "exe_8bb65c3ee9e8",
  "status": "SUCCESS",
  "ontology": {"used": {"classes": ["sc:CustomerOrder", "sc:Inventory", "sc:ProductionOrder"],
                        "properties": ["sc:order_id", "sc:available_qty", "sc:forecast_end"],
                        "relations": ["sc:requires", "sc:triggers"]}},
  "reference_chain": {"asset": {"id": "asset:supplychain.customer_order", "version": "1.2.0"},
                      "definition": {"id": "B2.3-RULE-003", "source": "B2"},
                      "mapping": {"revision": "map_v3", "source": "A5"},
                      "config": {"id": "cfg_v7", "source": "C2"},
                      "service": {"id": "svc.delivery.commit-check", "version": "1.0.0"}},
  "human_summary": {
    "did": "检查订单 SO1001 能否在 4 月 10 日交付",
    "data_used": [{"what": "成品 FG_A100 在 PLANT1 的可用量", "value": "20 件", "as_of": "2026-04-02"}],
    "based_on": [{"rule": "B2.3-RULE-003", "text": "承诺交期风险预警"}],
    "conclusion": {"value": "不可承诺", "reason": "缺口 160 件"},
    "verify": {"evidence_id": "evd_...", "digest": "sha256:...", "replay": "重跑一次结果应相同"}
  },
  "result_digest": "sha256:1ac56b68f87ecce79fc800f63041c84a"
}
```

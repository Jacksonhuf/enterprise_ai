# F/G · D/E · A/B/C 全功能端到端联调测试报告

> 测试窗口：2026-12-15 23:43 至 2026-12-16 00:35（Asia/Shanghai）  
> 仓库分支：`feature/e2e-fullstack-integration-20261209`  
> 代码基线：`c0b65e7`（工作树另有本次之前已存在的未提交前端修改）  
> 范围：本地真实服务、真实模型、真实测试数据库；不是生产验收。  
> 对照文档：`方案材料/交付设计/联调测试/20261208-DE-ABC-FG架构与时序.html`

## 1. 结论

本次完成了运行期主链和配置期主要路径的真实联调，并把可复核的原始结果保存在
[`artifacts/e2e-20261215/`](artifacts/e2e-20261215/)。

| 范围 | 结论 | 关键结果 |
|---|---|---|
| F/G 运行期 → D/E → A4/C2/Ontop/MySQL → D3 | **通过** | 350/400 两档真实模型对话均 `SUCCESS`；4 行缺口与 MySQL 独立计算一致；证据可回查；跨租户读取 404 |
| F/G → A4 Context Bundle（配置工具路径） | **通过（测试应用）** | A4 `/api/a4/context-bundle` 200；`completeness=LIMITED`、`limits=LOCAL_STRUCTURE`、`truncated=true`；随后受权服务执行成功 |
| F/G 配置期资产目录（发现/搜索/分页/上下文） | **部分通过** | 测试授权后 demo-admin/engineer 可见 B1/B2/B32 共 4 个资产；搜索和分页通过；B1 执行上下文经 BFF **8s 超时 503**（[#471](https://github.com/Jacksonhuf/enterprise_ai/issues/471)） |
| F/G 证据与业务呈现 | **部分通过** | Evidence API、会话/消息绑定、图谱、跨租户拒绝通过；证据抽屉未展示 `business_evidence.basis.limits`（[#472](https://github.com/Jacksonhuf/enterprise_ai/issues/472)）；模型回答可能暴露内部 Bundle 字段（[#473](https://github.com/Jacksonhuf/enterprise_ai/issues/473)） |
| A/B/C A4 上下文与 C2 | **部分通过** | B1/B2/B32 专业上下文可读；C2 COUNT/LIST/source 形状有真实回执；C2 不支持形状返回 502（[#475](https://github.com/Jacksonhuf/enterprise_ai/issues/475)）；C1 不能作为 A4 消费端上下文根读取 |
| A/B/C A1/B1 编制 | **阻塞** | F/G demo bearer 转发到 A4 为 401；真实 WeKnora-local 令牌直连 A4 为 403；A1 资产数、B1 模型/版本数未变化 |
| D/E 执行与 D3 证据 | **部分通过** | 服务执行、D3 写库、证据 verify、11 次 C2 查询通过；D3 `mapping_version` 等于 `mapping_id`，未带 A5 修订 2，兼容证明/范围为空（[#474](https://github.com/Jacksonhuf/enterprise_ai/issues/474)） |
| D/E B2 指标 / B3 执行 | **未通过/未覆盖** | 当前本地 D/E 运行在 rules-only downstream；直调指标返回 503；D/E 能力目录无 B3；A4 B2 指标执行就绪为 `NOT_READY` |
| 兼容桥 | **通过** | F/G 旧目录/上下文接口 404；A4 不可用时 F/G 资产目录 503，服务目录仍 200，未静默回退到 D/E |

**已创建跟踪问题**：[#471](https://github.com/Jacksonhuf/enterprise_ai/issues/471)、
[#472](https://github.com/Jacksonhuf/enterprise_ai/issues/472)、
[#473](https://github.com/Jacksonhuf/enterprise_ai/issues/473)、
[#474](https://github.com/Jacksonhuf/enterprise_ai/issues/474)、
[#475](https://github.com/Jacksonhuf/enterprise_ai/issues/475)。

## 2. 范围与判定口径

### 2.1 对照的节点范围

按时序 HTML 的四个部分逐项核对：

- 配置期资产浏览：12 个编号动作（打开目录/搜索/翻页 → BFF → A4 发现 →
  A/B/C 读资产/专业内容 → 返回候选/上下文 → 浏览器展示 → 打开详情 →
  上下文预览）；
- 配置期资产编制：6 个编号动作（A1 登记、B1 模型导入/版本、返回）；
- 兼容分支：显式桥接的边界；
- 运行期完整时序：16 个编号动作（用户提问 → A4 Bundle → D/E 结构化任务 →
  D1/A4 执行上下文 → D2/C2 → Ontop → C2 回执 → D3 证据 → 证据/graph →
  回答与依据）；
- “模块内部依赖”页：A4 对 A1/A5/A6/B1/B2/B32/B3/C1 的同进程依赖、受信宿主
  装配、A/B/C 编制入口、C2→Ontop→MySQL、D/E 内部路径、证据/决策存储。

### 2.2 判定口径

| 口径 | 定义 |
|---|---|
| **端到端通过** | 从 F/G 浏览器或 F/G HTTP 入口发起，真实调用 D/E、A4、C2、Ontop 和 MySQL，业务结果、证据和独立数据对账一致 |
| **模块级补验** | 直接调用真实 A4/C2/D/E 接口、真实数据库和真实授权，但不经过 F/G；只用于补充节点证据，不计作 F/G 端到端 |
| **配置/夹具** | 本地测试授权、C2 manifest、测试应用和重启；产物单独记录，不代表生产默认配置 |
| **阻塞** | 当前环境没有可用的可写授权、身份或运行模式，无法完成真实调用 |
| **未覆盖** | 未执行、样本不足或当前构建不提供对应能力；不写成通过 |

### 2.3 重要测量限制

1. 共享 `module_trace.jsonl` 对 A/B/C 只记录 HTTP 边界
   （`asset_context`、`semantic_query`），不能把“A/B/C 边界次数”当作
   A1/A5/A6/B1/B2/B3/C1 每个内部节点都执行过的证明。内部依赖的证据来自
   A4 上下文响应、A4/C2 真实回执、MySQL 事实和直接 A4 探测。
2. A4 `context-bundle` 没有进入共享 module trace；本次用 A4 访问日志
   （`a4-e2e-restart.log` 第 7、60 行）和直接 bundle 探测记录该节点。
3. 运行期 350/400 的 D/E 服务执行中，A4 上下文由 D/E 调用两次
   （D1/D2 各一次）；这属于 D/E 路径，不是 F/G 运行时自己读取 Bundle。
   基线应用 `channel-replenishment-449` 的 `release-seed-1` 只发布
   `cognitive_call_service`，没有发布 `cognitive_get_asset_context`；
   因此基线应用的对话没有 R2/R3 节点。R2/R3 在测试应用
   `app_fc02ffb7323afb8284a6d236` 上验证。
4. 生产身份（OIDC/JWKS/AuthKit）未接入本次环境；本次使用 F/G demo
   身份和 A4 的 WeKnora-local 预生产适配器。结果不能替代生产身份验收。

## 3. 环境、代码与测试夹具

### 3.1 服务与端口

| 组件 | 地址 | 作用 |
|---|---|---|
| F/G BFF（validation） | `127.0.0.1:8080` | demo 身份、应用、会话、证据、A4 代理 |
| F/G 前端（Vite） | `127.0.0.1:5173/apps` | Edge/Playwright 实际浏览器路径 |
| D/E（compat API） | `127.0.0.1:8034` | 服务执行、D1/D2 任务、D3 证据、A4/C2 适配 |
| A/B/C trusted host | `127.0.0.1:18082` | A4 发现/上下文、B1 编制代理、C2 HTTP |
| Ontop | `127.0.0.1:18731` | 只读 SPARQL → MySQL |
| MySQL 8.4 | `127.0.0.1:3306` | `Ontology_Demo_Database` 测试库 |

真实模型：应用使用 `local-agent-449`（`deepseek-chat`），由 BFF 通过真实
DeepSeek API 调用。业务数据快照为 **2026-04-02**，不是实时库存。

### 3.2 代码与身份

- 分支：`feature/e2e-fullstack-integration-20261209`；HEAD `c0b65e7`。
- 工作树存在本次之前已有的未提交前端修改
  `frontend/src/cognara/evidencePresentation.ts`、
  `frontend/src/cognara/views/Chat.vue`；本次未修改产品业务代码。
- F/G 使用 demo-user（tenant 42）、demo-engineer、demo-admin、
  demo-outsider（tenant 43）。demo-user/engineer/admin 只有授权测试主体
  才能进入 A4 目录；demo-user 没有应用构建权限。
- A4 使用 WeKnora-local HMAC 预生产身份；D/E 通过服务令牌与短期委托调用
  F/G 身份/授权检查。生产 AuthKit/JWKS、外部 Harness 图形界面不在本次
  范围。

### 3.3 本次测试夹具

为使配置期目录和 Bundle 节点可测，在本地测试环境中做了以下**测试夹具**
修改，不是产品默认配置：

1. `/var/lib/abc-470/policy.json` 增加 `42/demo-admin`、`42/demo-engineer`
   对 B1 模型、B2 指标、B2 术语、B32 方法的临时授权，并增加测试应用
   `42/app_fc02ffb7323afb8284a6d236` 对 B1 资产/模型的授权。原文件备份为
   `policy.json.bak-e2e-20261215`。
2. `/var/lib/abc-470/manifest.json` 的 C2 `scope.applications` 增加测试应用
   `42/app_fc02ffb7323afb8284a6d236`；原文件备份为
   `manifest.json.bak-e2e-20261215`。A4 进程为加载新 manifest 重启过。
3. F/G 新建测试应用 `app_fc02ffb7323afb8284a6d236`，发布
   `release_e0f3c34aa9ff43a96128479f`，工具为
   `cognitive_get_asset_context` + `cognitive_call_service`；并创建应用/
   资产/服务授权。
4. 基线应用 `channel-replenishment-449` 的当前发布仍为
   `release-seed-1`。撤销/恢复测试把 `grant-service` 停用后新建了
   `grant_204fc357e252534026277b4d`；生效授权存在，旧 `grant-service` 为
   inactive。
5. 第一次测试应用的 bundle+service 执行因测试应用尚未加入 C2 manifest
   而在 C2 403 失败（`out/chat_bundle350.json`）；加入 manifest 并重启 A4
   后 `out/chat_bundle350b.json` 通过。该 503 是夹具配置过程，不是 C2
   产品失败。

测试未修改 `main` 或 PR #440；以上修改只在本地测试栈和本分支工作树。

## 4. 覆盖矩阵

### 4.1 配置期：资产浏览（C1–C12）

| 节点 | 测试输入/路径 | 实际结果 | 判定 |
|---|---|---|---|
| C1 浏览器打开目录/搜索/翻页 | Edge 打开 `/assets`（demo-admin）；搜索“物料”/“Replenishment”；BFF `limit=1` 分页 | UI 默认 4 张卡；搜索“物料”收敛为 1；BFF 分 4 页返回 B2 指标、B1 模型、B32 方法、B2 术语 | 通过（列表/搜索/分页）；UI “加载更多”未单独点击 |
| C2 BFF→A4 发现授权候选 | `GET selectors/assets`（demo-admin/engineer/user/outsider） | admin/engineer 200 且 4 项；user/outsider 403；目录来源 `ABC_A4` | 通过（测试授权后） |
| C3 A4→A/B/C 读资产/生效版本/语义/关系 | A4 context 对 4 个资产（STANDARD/EXECUTION_CONTEXT） | B1 1.1.1；B2/B32 专业标题/摘要/就绪状态返回；`associations=[]`；C1 资源 context 404 | 部分（专业内容可读；关系/C1 未覆盖） |
| C4 A/B/C→A4 返回授权内容与版本 | 同上 | 4 个资产 STANDARD 200；B2/B32 `execution_readiness=NOT_READY`；B1 `EXECUTION_CONTEXT` 直连 A4 200 | 通过（上下文内容）；执行就绪限制明确 |
| C5 A4→BFF 候选/匹配证据/Exact | BFF 搜索响应字段 | 只有 `catalog_source/items/next_cursor`；未观察到 match evidence、Exact、completeness 字段 | 部分：BFF 未透出图示的匹配证据/Exact |
| C6 BFF→浏览器列表/分页 | 浏览器目录 + BFF 分页 | 列表/搜索通过；BFF 分页通过；浏览器默认 4 项，未触发“加载更多” | 通过（有限数据集） |
| C7 点开资产详情 | Edge 点击 B1 模型“查看详情” | 详情抽屉打开；A4 执行上下文请求显示“A4 资产目录暂不可用”，约 8s 后 503 | **部分/失败**（B1 详情超时，见 #471） |
| C8 BFF→A4 上下文预览 | B1/2 指标/术语/B32 上下文 | B2/B32 `EXECUTION_CONTEXT` 200 但 NOT_READY；B1 经 BFF 503；B1 直连 A4 200，7.6–9.1s（记录中的 6 次为 7.7–8.5s） | 部分 |
| C9 A4→A/B/C 聚合专业内容/关系/约束 | A4 context 响应 | B1/B2/B32 专业内容返回；A5 关联为空；B2/B3/C1 缺失由 Bundle 的 `LIMITED` 明确；C1 不作为消费者上下文根 | 部分 |
| C10 A/B/C→A4 返回上下文 | 同上 | 专业内容、版本、生命周期状态可核对；关系空；C1 404 | 部分 |
| C11 A4→BFF 上下文预览 | BFF context 结果 | 同 C8/C10 | 部分 |
| C12 BFF→浏览器展示详情 | Edge 目录详情 | B1 显示目录来源、业务标识、目录错误；B2/B32 未逐一点击 | 部分 |

C3/C9/C10 的具体数据库对账：

- A1 资产行存在，A6 生命周期为 `EFFECTIVE`，B1 版本为 1.1.1；
- B1 模型 `7877fb757aed4d6dadbe9abf149e5329` 的 A4
  `EXECUTION_CONTEXT` 返回 `COMPATIBLE`，配置引用为
  `abc-val-replenishment` revision 6；
- A5 映射 `abc-val-replenishment` 的 `current_revision=2`；
- B2 指标 `metric-shortage-qty` 的 `EXECUTION_CONTEXT` 为 `NOT_READY`，
  说明它不是当前可执行指标；B32 方法同样为 `NOT_READY`。

直接 A4 对 tenant 3 的额外探测：discover 只返回了 3 个专业资产
（B2 指标、B2 术语、B32 方法）；策略中的 B1 `supply-chain` 和 3 个 C1
资源在消费端 context 返回 404。该结果说明“策略授权集合”与“A4 消费端可发现/
可读集合”并不等价；它是当前本地数据/审批/生命周期配置的覆盖边界，不能
用策略数量直接推断可浏览数量。

### 4.2 配置期：资产编制（A1–A6）

| 节点 | 测试输入 | 实际结果 | 判定 |
|---|---|---|---|
| F/G→A1 登记 | `POST /api/v1/cognitive/authoring/assets`（demo-engineer，Bearer demo）；直连 A4 同类请求（真实 tenant 3 令牌） | F/G 代理 401 `AUTHENTICATION_REQUIRED`；直连 A4 403 `AUTHORIZATION_DENIED` | **阻塞** |
| F/G→B1 模型导入/版本 | `POST /api/v1/cognitive/authoring/model-imports`（两种凭据） | F/G 代理 401；直连 A4 403 | **阻塞** |
| A6 生命周期/版本激活 | 现有 A6 读取；编写/激活动作未执行 | 现有资产为 `EFFECTIVE`；本次没有新版本 | 未覆盖写入路径 |
| A5 映射编制 | 现有 A5 读取 | 映射存在、revision 2；编制/发布未执行 | 未覆盖写入路径 |
| F/G 应用创建/保存/发布（F/G 自身配置） | 新建 `E2E B Bundle 20261215`，保存草稿、release-check、release | 创建 200、保存 200、check 200 PASS、release 200；生成 `release_e0f3...` | 通过（F/G 应用配置；不等同于 A1/B1 资产编制） |

A1/B1 编制阻塞原因：当前预生产 trusted host 的显式授权策略是只读的
（未授予 `a1.register`、`b1.register`/`b1.import` 等写动作），且本地
没有配置责任目录；F/G 的 demo bearer 又不是 WeKnora 令牌，A4 的
WeKnora-local 验证器会在鉴权阶段以 401 拒绝。直接使用真实 WeKnora-local
令牌虽然能通过身份验证，但会因写授权/责任目录缺失返回 403。
本次检查 A1 资产数仍为 8、B1 模型为 2、版本为 3，没有伪造或插入编制结果。

### 4.3 兼容分支

| 检查 | 实际结果 | 判定 |
|---|---|---|
| F/G 旧 `FG_CATALOG_MODE=bridge` / D/E 目录桥路径 | 当前 F/G 代码不再提供该运行时分支；`/internal/v1/assets/discover`、`/internal/v1/assets/context` 404 | 通过（已移除） |
| D/E 旧控制台 `/d/v1/assets` | 仍返回 `FG_VALIDATION` 旧目录（200） | 不是 F/G 资产目录；遗留控制台接口，不能作为 F/G 目录来源 |
| A4 不可用时 F/G 资产目录 | 隔离启动第二个 BFF，指向不可达 A4：资产目录 **503**；服务目录仍 **200**；runtime-status `catalog_source=ABC_A4` | 通过（失败关闭，无静默回退） |
| A4 桥接/降级旧接口 | `/e/v1/assets/discover` 等 404 | 通过（当前 F/G 未使用） |

`/d/v1/assets` 遗留接口仍可访问这一点需要保留为兼容面风险：它不在 F/G
主路径中，但若其他调用方直接访问，会看到与 A4 目录不一致的验证目录。
本次没有把它当作 F/G 资产成功来源。

### 4.4 运行期（R1–R16）

| 节点 | 结果 | 说明 |
|---|---|---|
| R1 用户提问 | 通过 | 350/400/测试应用真实模型对话均 200 |
| R2 F/G 请求 A4 Bundle | 通过（测试应用） | 基线 `release-seed-1` 未发布 context 工具；测试应用 A4 `/api/a4/context-bundle` 200 |
| R3 A4 返回 Bundle | 通过（测试应用） | `completeness=LIMITED`，`limits/warnings=LOCAL_STRUCTURE`，`truncated=true`；B2/B3/C1 缺失被明确标注 |
| R4 F/G 提交结构化任务 | 通过 | `service-executions` 200；`replenishment-gap@v1.1`，SO1002/350 |
| R5 D1 取执行上下文 | 通过 | A4 `EXECUTION_CONTEXT` 200，`COMPATIBLE`，config revision 6；D/E 模块 trace 记录 2 次 A4 context |
| R6 A4 返回 Exact/Config/Scope | 通过（配置/依赖）；范围字段有缺 | config ref 和 C2 依赖存在；D3 的 compatibility/scope 字段为空（#474） |
| R7 D2 发起受控查询 | 通过 | 每次服务执行 11 个 C2 LIST 查询；D/E C2 日志有 call_id、行数、has_more、scope_ref |
| R8 C2→Ontop/SPARQL | 通过（回执） | C2 响应有 call_id/config/scope_ref/has_more/submitted_sparql_digest；未单独记录 Ontop 进程级日志 |
| R9 Ontop 返回结果+回执 | 通过 | 订单、BOM、库存查询返回 1/4/5 行，回执与请求匹配 |
| R10 C2→D/E | 通过 | 11 次回执全部被 D2 消费；服务结果为 4 行缺口 |
| R11 D3 写证据 | 通过 | evidence_id、execution_id、result_digest 落库；verify recomputed_digest 匹配 |
| R12 返回 evidence_ref | 部分/契约差异 | 实际服务响应返回 step_executions.execution_id；F/G 通过 execution_id 回读证据；未看到单独的 `evidence_ref` 字段 |
| R13 D/E→F/G 结果+证据 | 通过 | BFF 消息 `result.status=SUCCESS`、execution_id 持久化 |
| R14 F/G 请求证据/graph | 通过 | evidence 200、graph 200；4 步业务过程 |
| R15 D/E 返回证据/graph | 通过 | BFF 200 下返回同一 execution_id；跨租户 404 |
| R16 F/G 回答+依据 | **部分通过** | 数值表和 evidence 同源；证据抽屉缺 basis limits（#472）；模型回答可能含内部 Bundle 字段（#473） |

计数说明：基线 350/400 每次真实 D/E 服务执行的共享 trace 均有
`A4 x2`、`C2 x11`、`D x1`、`D/E x1`、`F/G x1`，A/B/C 边界 13 条。
这 13 条只证明 A/B/C HTTP 边界收到并处理了 2 次 A4 上下文调用和 11 次
C2 查询；不证明 A1/A5/A6/B1/B2/B3/C1 的每个内部业务节点都被单独执行。
内部节点证据见 §4.5 和 §5.3。

### 4.5 模块内部依赖

| 依赖/节点 | 实际证据 | 判定 |
|---|---|---|
| A4→A1 资产 | A4 context 返回资产 ID/名称/类型/owner；A1 表存在行 | 通过（读取） |
| A4→A6 生命周期/版本 | `status=EFFECTIVE`、`lifecycle_revision=1`、`activation_revision=1` | 通过（读取） |
| A4→B1 模型 | `model_label`、`package_digest`、版本 1.1.1、review_revision 1 | 通过 |
| A4→B2 指标/术语 | B2 指标/术语 context 200；专业标题、摘要、review_revision；指标执行就绪 `NOT_READY` | 上下文通过；执行未覆盖 |
| A4→B32 方法 | B32 context 200，专业标题/摘要，执行就绪 `NOT_READY` | 上下文通过；执行未覆盖 |
| A4→B3 判断/决策 | A/B/C 专业 context 有 B32 方法；D/E 能力目录无 B3 执行能力 | 部分/未覆盖 |
| A4→A5 映射 | A5 表有 `abc-val-replenishment` revision 2；A4 执行引用含 mapping ID；A4 associations 为空 | 部分：映射配置可读，A4→A5 关联数据未覆盖 |
| A4→C1 资源 | C1 资源不能作为 A4 消费端 context 根（404）；C2 运行期读取真实订单/BOM/库存 | 部分：C1 数据链通过 C2 覆盖，A4 目录/上下文未覆盖 |
| 受信宿主身份/A4/C2 装配 | WeKnora-local 令牌、A4/C2 HTTP、服务委托、BFF introspect 均工作 | 通过（预生产身份） |
| A/B/C A1/B1 编制入口 | F/G 代理 401；真实令牌直连 403 | 阻塞 |
| C2→Ontop→MySQL | C2 真实查询 200；MySQL 独立对账匹配；C2 HTTP 回执完整 | 通过 |
| D/E fg_api/D1/D2/D3/E | 服务执行 200；D 任务 SUCCESS；D3 evidence verify 匹配 | 通过 |
| 证据/决策存储 | D3 evidence 存储/读取/verify 通过；本次服务未产生新决策，决策存储未单独验证 | 部分 |

### 4.6 失败、拒绝和边界分支

| 用例 | HTTP | 业务结果 | 判定/原因 |
|---|---|---|---|
| F/G 目录：demo-user / demo-outsider | 403 | `AUTHORIZATION_DENIED` | 角色/租户隔离通过；目录仅构建角色 |
| F/G 目录：demo-admin/engineer（测试授权） | 200 | 4 个资产；搜索/分页 | 通过（夹具授权） |
| 跨租户 evidence（demo-outsider 读 demo-user 会话） | 404 | `ASSET_UNAVAILABLE` | 通过 |
| 未绑定/未知消息的 evidence | 404 | `ASSET_UNAVAILABLE` | 通过 |
| D/E 缺服务授权/撤销服务 grant → 直接服务执行 | 403 | `AUTHORIZATION_DENIED` | 通过；撤销后 F/G 对话也拒绝且没有 execution_id |
| D/E 缺 delegation | 401 | `AUTHENTICATION_REQUIRED` | 通过 |
| D/E 错误 invocation purpose | 401 | `Invalid invocation purpose` | 通过 |
| D/E 无服务凭据 | 401 | `Invalid service credential` | 通过 |
| D/E tenant 3 / demo-outsider 访问 | 403 | `AUTHORIZATION_DENIED` | 通过 |
| D/E 入参：target 0 / 100001 / SO9999 / 缺 target | 400 | `INVALID_REQUEST` | 通过（schema） |
| D/E 未知服务版本 | 503 | `CAPABILITY_UNAVAILABLE` | 通过（未发布/不存在） |
| D/E 未知服务 ID | 403 | F/G 授权拒绝 | 通过（先授权后目录） |
| 撤销服务 grant 后 F/G 对话 | 200 SSE | 回答“未取得已授权...”，无 execution_id | 通过（业务拒绝，非编译/网络错误） |
| A4 不可用时 F/G 资产目录 | 503 | `CAPABILITY_UNAVAILABLE`；服务目录 200 | 通过（无静默桥接） |
| F/G 旧 A4 目录桥接口 | 404 | 不存在 | 通过（移除） |
| D/E 遗留 `/d/v1/assets` | 200 | 旧验证目录 | 遗留口径，非 F/G 路径；不作为通过来源 |
| A1/B1 编制 | 401/403 | 身份/授权拒绝 | 阻塞 |
| B2 指标直调 | 503 | `Downstream data integration is disabled; no Mock fallback` | 未覆盖/环境规则 |
| B2 指标 A4 context（app） | 404 | 资产不可访问/授权范围不含 | 未覆盖 |

## 5. 主链逐节点执行审查

### 5.1 完整序列：测试应用 bundle + service（`bundle350b`）

运行标识：session `session_2ffda167d321dd90d83af669`，
message `message_602d1cab5dd474a22ed80c66`，
execution `exe_6015b073296f4bacb182ee14ae01d57f`，
service execution `svc_88b1311403f04d2f9c79a96b`，
evidence `evd_93f7fd760a474c1a9526aad755155b23`，
总耗时 55,160ms，HTTP 200，业务 `SUCCESS`。

| 节点 | 输入摘要 | 输出摘要 | 预期/实际 | 业务状态 | HTTP | 判定 | 证据/耗时 |
|---|---|---|---|---|---|---|---|
| R1 提问 | SO1002 目标 350；要求先读上下文 | 回答、4 行表、execution_id | 有答案且可回查 / 实际满足 | SUCCESS | 200 | 通过 | `chat_bundle350b.json`；55,160ms |
| R2 F/G→A4 Bundle | asset 7877；app/release；STANDARD | `completeness=LIMITED`，`limits=LOCAL_STRUCTURE`，`truncated=true` | 读取 Bundle / 实际返回 LIMITED Bundle | OK | 200（A4） | 通过（测试应用） | A4 访问日志 `a4-e2e-restart.log:7`；`a4_bundle_probe.json`；直接探测 612ms |
| R3 A4→F/G Bundle | 同 R2 | Bundle 内容（B1 本地结构，含关系/限制） | 返回授权内容/版本 / 实际返回 | OK | 200 | 通过 | `a4_access_bundle_log.txt`，`a4_bundle_probe.json` |
| R4 F/G→D/E 结构化任务 | service `replenishment-gap@v1.1`；SO1002/350 | service_execution `svc_88b...`；SUCCESS | 提交并执行 / 实际执行 | SUCCESS | 200 | 通过 | `chat_bundle350b.json`；D/E service 50,399ms |
| R5 D1 取执行上下文 | asset 7877；EXECUTION_CONTEXT | status COMPATIBLE；config revision 6 | 取上下文 / 实际取到 | OK | 200（A4） | 通过 | D/E trace A4 context x2，约 6.9s/次 |
| R6 A4 返回 Exact/Config/Scope | 版本 1.1.1；config ref；query 依赖 | 依赖 `be08.query`；config asset/mapping/revision；范围字段部分为空 | 精确引用/配置/范围 / 引用和配置通过，范围字段有缺 | OK | 200 | 通过（有缺） | A4 context / `internal_evidence_bundle350.json` |
| R7 D2 发起受控查询 | 11 个 LIST 查询（订单、成品、BOM、库存等） | 11 个 C2 回执 | 受控查询 / 实际 11 次成功 | SUCCESS | 200×11 | 通过 | `chat_bundle350b.json` C2 x11 |
| R8 C2→Ontop | 查询 IR；配置 6；scope ref | 订单 1 行、BOM 4 行、库存 5 行等；SPARQL digest；回执 | 查询真实数据 / 实际有行 | OK | 200 | 通过（无独立 Ontop 日志） | C2 回执；`c2_probe.json` |
| R9 Ontop 返回 | 数据行与回执 | scope_ref/call_id/has_more/config | 回执可核对 / 实际匹配 | OK | 200 | 通过 | C2 `meta` |
| R10 C2→D/E | 11 个回执 | D2 计算 4 行缺口 | 结果一致 / 实际一致 | SUCCESS | 200 | 通过 | `chat_bundle350b.json`；`sql_reconcile.json` |
| R11 D3 写证据 | 执行结果、步骤、来源、主体 | evidence `evd_93f7...`；verify `matches=true` | 写证据且可复核 / 实际匹配 | SUCCESS | 200（verify） | 通过 | `internal_evidence_bundle350.json` |
| R12 返回 evidence_ref | execution_id 关联 | 返回 step execution_id；F/G 以 execution_id 回读 | 返回结果+证据引用 / 无独立 evidence_ref 字段 | SUCCESS | 200 | 部分（契约差异） | `chat_bundle350b.json`、证据 API |
| R13 D/E→F/G | 服务结果+execution_id | BFF 消息 `result.status=SUCCESS` | 结果进入会话 / 实际进入 | SUCCESS | 200 | 通过 | 会话消息加载、`chat_bundle350b.json` |
| R14 F/G 请求证据/graph | execution+session+message | evidence 200、graph 200 | 可按同次执行回读 / 实际满足 | SUCCESS | 200 | 通过 | `evidence_bundle350b.json`；owner 340ms、graph 453ms |
| R15 D/E 返回证据/graph | 同次 evidence | 4 步业务过程+结果表 | 一致 / 实际一致 | SUCCESS | 200 | 通过 | `evidence_bundle350b.json`、`ui/e2e-bundle-350-drawer.txt` |
| R16 回答+依据 | 模型回答、结构化结果、证据抽屉 | 表格数值一致；抽屉缺 basis limits；模型回答曾出现内部字段 | 用户可见业务依据 / 部分满足 | SUCCESS | 200 | **部分通过** | #472、#473 |

### 5.2 回归与直接调用记录

| 用例 | 路径/输入 | HTTP | 业务状态 | execution_id / service_execution_id | evidence / 摘要 | 耗时 | 判定 |
|---|---|---|---|---|---|---|---|
| 基线 350 API | demo-user + 真实 DeepSeek + `replenishment-gap@v1.1` | 200 | SUCCESS | `exe_fd82...` / `svc_e427...` | `evd_8f94...`；digest `0cb5...`（完整见文件） | 54,222ms | 通过 |
| 基线 400 API | 同上，目标 400 | 200 | SUCCESS | `exe_7bea...` / `svc_eda8...` | `evd_d59c...`；digest `ae0c...` | 54,038ms | 通过 |
| 基线 350 UI | Edge 真实应用，350 | 200 | SUCCESS | `exe_b3f157...` | 表格 4 行；证据抽屉 4 步；无资产 ID | 真实模型，页面通过 | 通过（数值/抽屉）；basis limits 缺 |
| 基线 400 UI | Edge 真实应用，400 | 200 | SUCCESS | `exe_aa5746...` | 表格 4 行；证据抽屉 4 步；无资产 ID | 真实模型，页面通过 | 通过（数值/抽屉）；basis limits 缺 |
| 测试应用 API bundle | app_fc02...；SO1002/350；context+service | 200 | SUCCESS | `exe_6015...` / `svc_88b1...` | `evd_93f7...`；A4 bundle LIMITED | 55,160ms | 通过（含 R2/R3） |
| 测试应用 UI bundle | Edge；app_fc02...；同问题 | 200 | SUCCESS | `exe_41b3b6...` | 表格 4 行；A4 context-bundle 200；回答未含资产 ID | 真实模型，页面通过 | 通过；模型措辞不稳定 |
| 直接 D/E 服务 | SO1002/350；真实委派；无 F/G 会话 | 200 | SUCCESS | `exe_0202...` / `svc_9d7d...` | `evd_eb69...`；verify=true | 52,488ms | 模块级通过；F/G 需会话绑定才能读证据 |
| 配置期 bundle 直测 | app_fc02...；asset 7877；STANDARD | 200 | OK | — | `completeness=LIMITED`；`limits/warnings=LOCAL_STRUCTURE` | 612ms | 通过（用于记录 R2/R3 输出） |

说明：测试应用 UI 的 A4 `context-bundle` 记录在 `a4-e2e-restart.log:60`；
API bundle 记录在同文件第 7 行；直接 bundle 探测在第 74 行。基线应用
`release-seed-1` 没有 `cognitive_get_asset_context`，因此没有 R2/R3。

### 5.3 配置期上下文与内部依赖的证据

- B1 模型 context（A4 直连，demo-user/demo-admin）：200，耗时
  7.6–9.1s（多次实测；记录文件中的 6 次为 7,678–8,481ms）；
- B1 模型 context（F/G BFF，demo-admin）：503，约 8.19s；BFF 客户端
  8s timeout 是直接原因，见 #471；
- B2 指标/术语/B32 方法 context（A4/BFF）：200；`execution_readiness=NOT_READY`；
- C1 资源作为 A4 消费者 context 根：404；
- C2 允许形状（通过真实 C2 HTTP）：
  - COUNT `customer-order`（带/不带 SO1002 subject）：200，count=1；
  - LIST `customer-order.orders`：200，1 行；
  - LIST `inventory.inventory.quantity`，limit=1：200，1 行，`has_more=true`；
  - LIST `customer-order.quantity`、COUNT+LIMIT/字段等未允许形状：502
    `QUERY_TERM_UNSUPPORTED`；越权/无授权：403。
- A/B/C 共享 trace 的边界计数为每次服务执行 13 条（2 次 A4+11 次 C2），
  不能覆盖 A1/A5/A6/B1/B2/B3/C1 每个内部节点；这些节点的判断依据是
  A4 context 内容、C2 回执、MySQL 数据与直接 A4 探测。

## 6. 独立数据对账与证据一致性

### 6.1 独立 MySQL 计算

直接从 `Ontology_Demo_Database` 取 SO1002 订单、FG_A100 成品可用量、
4 条 BOM 行和对应库存，按“待产 = 目标 − 成品可用；需求 = 待产 ×
用量 × 损耗；原始缺口 = max(0, 需求 − 可用库存)”独立计算。结果：

| 目标 | 订单原始量 | 成品可用 | 待产 | 芯片 | 电路板 | 外壳 | 测试套件 | 与证据比 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 350 | 200 | 20 | 330 | 276.6 | 13.3 | 70 | 110 | 一致 |
| 400 | 200 | 20 | 380 | 327.6 | 63.8 | 120 | 160 | 一致 |

对应证据：`out/sql_reconcile.json`；350/400 的 `chat_350.json`、
`chat_400.json` 的 `answer.result.result.rows`；BFF evidence 的
`business_evidence.answer.rows`；UI 回答表格。

### 6.2 同一次执行的一致性

| 检查 | 结果 |
|---|---|
| BFF business_evidence 的 answer 表 = D3 结果表 = UI 表 | 350/400/测试应用均一致（4 行） |
| BFF `verification.result_digest` = D3 证据 `result_digest` | 一致（350 `0cb5...`、400 `ae0c...`、bundle `4323...`，完整值见文件） |
| D/E `/d/v1/evidence/{id}/verify` 的 `recomputed_digest` | 与 `result_digest` 一致，`matches=true` |
| 跨租户 evidence | demo-outsider 404 `ASSET_UNAVAILABLE` |
| 未绑定/错误 message 的 evidence | 404，不能通过猜测读取 |
| 证据抽屉与模型回答 | 数值一致；抽屉缺业务 basis limits（#472）；模型回答可能含内部 Bundle 字段（#473） |

### 6.3 证据反馈的主要缺口

- D3 证据中 `mapping_id` 与 `mapping_version` 都是 `abc-val-replenishment`，
  未反映 A5 `current_revision=2`；`compatibility_proof`、`scope_ref` 为空，
  顶层 `c2` 为空；虽然服务确实执行了 11 次 C2 查询，D3 只能追到配置
  revision 6，不能追到 A5 映射修订和兼容证明（#474）。
- `business_evidence.basis.limits` 是 D/E 结构化输出，但 F/G 证据抽屉
  只显示 `calculation_basis.limitations` 的一条技术说明（#472）。
- 测试应用回答出现 `asset_id`、`completeness`、`LIMITED`、
  `LOCAL_STRUCTURE`、`truncated`、`svc_...` 等内部字段；这是一次真实
  LLM 输出，另一次浏览器运行未出现，说明存在不确定性（#473）。

## 7. 缺陷、阻塞和后续跟踪

| 编号 | 模块 | 类型/严重度 | 结论 | 证据/链接 |
|---|---|---|---|---|
| #471 | F/G | 缺陷/高 | BFF A4 context 客户端 8s 超时小于 B1 `EXECUTION_CONTEXT` 约 7.6–9.1s 的实际耗时，配置期详情稳定 503；运行时主链因 D/E 18s、bundle 16s 不受此点影响 | `out/a4_context_latency.json`、`out/config_probe.json`、`ui/catalog-detail.png`；[#471](https://github.com/Jacksonhuf/enterprise_ai/issues/471) |
| #472 | F/G | 缺陷/中 | 证据抽屉未展示 `business_evidence.basis.limits`（替代料/后续到货/采购取整/不构成承诺） | `out/evidence_350.json`、`ui/so1002-350-drawer.txt`；[#472](https://github.com/Jacksonhuf/enterprise_ai/issues/472) |
| #473 | F/G | 缺陷/中高 | 启用 Context Bundle 后模型回答可能暴露内部 asset_id、completeness/limits/truncated/service execution id；同一问题不同运行结果不同 | `out/chat_bundle350b.json`、`ui/e2e-bundle-350-answer.txt`；[#473](https://github.com/Jacksonhuf/enterprise_ai/issues/473) |
| #474 | D/E | 契约缺口/中 | D3 未带 A5 映射修订 2；`mapping_version` 等于 mapping ID；兼容证明/范围为空；C2 回执未进入顶层证据 | `out/internal_evidence_350.json`、`out/evidence_350.json`；[#474](https://github.com/Jacksonhuf/enterprise_ai/issues/474) |
| #475 | A/B/C | 缺陷/低中 | C2 未允许查询形状返回 502 `QUERY_TERM_UNSUPPORTED`；允许形状受 manifest 固定配置限制 | `out/c2_probe.json`；[#475](https://github.com/Jacksonhuf/enterprise_ai/issues/475) |

### 7.1 未覆盖、阻塞和不适用

| 项 | 状态 | 原因/后续 |
|---|---|---|
| A1/B1 资产编制、A6 激活写入、A5 映射编制 | 阻塞/未覆盖 | 本地预生产 trusted host 的显式授权是只读；demo bearer 不被 A4 接受；真实令牌直连 403；缺少责任目录/写策略。需要可写授权、真实编制身份和目录装配后再验收 |
| B2 指标成功执行、B3 判断/决策执行 | 未覆盖/未通过 | 本地 D/E 为 rules-only downstream（直调指标 503）；A4 B2 指标/B32 方法上下文 `NOT_READY`；D/E 能力目录无 B3；不能把演示/模块级 handler 计为真实 E2E |
| A4→C1 资源上下文 | 部分 | C1 数据通过 C2→Ontop→MySQL 覆盖；但 C1 作为 A4 消费者 context 根返回 404；tenant 3 策略中的 B1 `supply-chain`/C1 也 404 |
| C2 EMPTY、跨表组合、过滤/分页/字段投影完整矩阵 | 未覆盖 | 当前 manifest 只允许固定 subject/字段/操作；没有空数据集或完整过滤器矩阵；COUNT/LIST/source 的成功与越权通过，未允许形状 502 |
| F/G 现有验收应用使用 A4 Context Bundle | 未覆盖 | `release-seed-1` 只发布 `cognitive_call_service`；R2/R3 仅在测试应用上验证；若要求所有运行期都读 Bundle，需要发布配置/默认模板调整 |
| 多步计划、部分失败、聚合证据 | 未覆盖 | 当前场景为单步服务（内部 11 个 C2 查询）；未构造 2–3 步 F/G PLAN 及部分失败 |
| G2 审计/outbox、调用号关联对账 | 未覆盖 | 本次聚焦运行时证据与 A4/B/C 节点；未做审计回读/跨域对账 |
| 生产 AuthKit/OIDC/JWKS、真实 IdP、外部 Harness GUI | 未覆盖 | 本机只验证 WeKnora-local 预生产身份；与生产身份不同 |
| 性能基准 P50/P95、并发、超时/重试/预算 | 未覆盖（仅有样本） | 350/400 对话 54–55s；D/E 直接执行 52.5s；11 个 C2 查询串行约 36s；A4 上下文 7.6–9.1s；样本不足，不能称性能验收 |
| 决策存储/历史决策回放 | 部分 | D3 证据读取/verify 通过；当前补货服务没有产生新决策；历史决策只做接口检查，不冒充本次执行 |

### 7.2 性能样本

| 路径 | 样本 | 耗时 | 备注 |
|---|---|---:|---|
| 基线对话（350/400） | 2 | 54.2s / 54.0s | 真实模型、2 次 A4 上下文、11 次 C2、D/E 服务 |
| 测试应用对话（bundle+service） | 1 | 55.2s | 同上，另有 A4 bundle |
| 直接 D/E 服务 | 1 | 52.5s | 无 F/G 会话 |
| A4 B1 EXECUTION_CONTEXT | 6 次记录 | 7.7–8.5s（历史多轮最高约 9.1s） | 与 BFF 8s 超时贴边 |
| C2 单次查询 | 多个 | 3.2–3.4s | 含 Ontop 查询；11 次串行是主要耗时 |
| A4 context-bundle 直测 | 1 | 0.6s | 仅 Bundle，不含执行上下文解析 |

这些是单机小样本观测，不构成 P50/P95、并发或容量验收；当前 75s BFF
对话超时相对约 55s 的观测值余量约 20s。

## 8. 复现、夹具清理和证据索引

### 8.1 复现要点

- 测试脚本位于本地 harness：`代码相关/联调harness/e2e-20261215/`
  （`chat_probe.py`、`de_probe.py`、`evidence_probe.py`、`c2_probe.py`、
  `config_probe.py`、`revocation_probe.py`、`ui_*.cjs`、`sql_reconcile.py`）。
- 测试脚本运行时从本地 WeKnora/D/E 进程环境读取服务凭据和签名密钥，
  不把 token/password 写入报告或产物；产物中的 principal 已按 D/E 规则
  脱敏。
- A4 为了加载测试应用 manifest 重启过一次；A/B/C 访问日志保存在
  `out/a4_access_bundle_log.txt`。base 分支和 PR #440 未改动。
- 测试应用的普通对话和测试授权属于测试夹具；复现前应按 §3.3 配置
  policy/manifest，否则 demo-admin/engineer 目录会 404/403，测试应用
  服务执行会被 C2 拒绝。

### 8.2 夹具清理

测试完成后**没有自动恢复**以下本地夹具，便于复查：

- `policy.json.bak-e2e-20261215`（policy）和
  `manifest.json.bak-e2e-20261215`（manifest）可用于回退；恢复后需重启
  A4 并清理/重建测试应用的 BFF 状态。
- 基线应用的 `grant-service` 已 inactive，替代授权
  `grant_204fc357e252534026277b4d` 生效；基线的 `release-seed-1`
  保持不变。
- 本地 BFF 状态新增测试应用、若干 session/evidence 和授权；未对生产
  环境做任何修改。

### 8.3 证据索引

| 证据 | 文件 |
|---|---|
| 运行汇总 | [`out/summary.json`](artifacts/e2e-20261215/out/summary.json) |
| 350/400 会话与 trace | [`out/chat_350.json`](artifacts/e2e-20261215/out/chat_350.json)、[`out/chat_400.json`](artifacts/e2e-20261215/out/chat_400.json) |
| 测试应用 bundle+service | [`out/chat_bundle350b.json`](artifacts/e2e-20261215/out/chat_bundle350b.json) |
| 直接 D/E 服务 | [`out/de_SO1002_350.json`](artifacts/e2e-20261215/out/de_SO1002_350.json) |
| 业务证据 API | [`out/evidence_350.json`](artifacts/e2e-20261215/out/evidence_350.json)、[`out/evidence_400.json`](artifacts/e2e-20261215/out/evidence_400.json)、[`out/evidence_bundle350b.json`](artifacts/e2e-20261215/out/evidence_bundle350b.json) |
| D3 内部证据 | [`out/internal_evidence_350.json`](artifacts/e2e-20261215/out/internal_evidence_350.json)、[`out/internal_evidence_400.json`](artifacts/e2e-20261215/out/internal_evidence_400.json)、[`out/internal_evidence_bundle350.json`](artifacts/e2e-20261215/out/internal_evidence_bundle350.json) |
| 配置期目录/分页/上下文 | [`out/config_probe.json`](artifacts/e2e-20261215/out/config_probe.json) |
| A4 Bundle 直测 | [`out/a4_bundle_probe.json`](artifacts/e2e-20261215/out/a4_bundle_probe.json)、[`out/a4_access_bundle_log.txt`](artifacts/e2e-20261215/out/a4_access_bundle_log.txt) |
| A4 上下文耗时 | [`out/a4_context_latency.json`](artifacts/e2e-20261215/out/a4_context_latency.json) |
| C2 形状矩阵 | [`out/c2_probe.json`](artifacts/e2e-20261215/out/c2_probe.json) |
| 拒绝/越权/撤销 | [`out/de_branches.json`](artifacts/e2e-20261215/out/de_branches.json)、[`out/revocation_probe.json`](artifacts/e2e-20261215/out/revocation_probe.json) |
| A4 不可用/兼容桥 | [`out/compat_probe.json`](artifacts/e2e-20261215/out/compat_probe.json) |
| A1/B1 编制 | [`out/author_probe.json`](artifacts/e2e-20261215/out/author_probe.json) |
| 应用创建/发布 | [`out/new_app_probe.json`](artifacts/e2e-20261215/out/new_app_probe.json) |
| B2 指标尝试 | [`out/b2_metric_probe.json`](artifacts/e2e-20261215/out/b2_metric_probe.json) |
| 独立 SQL 对账 | [`out/sql_reconcile.json`](artifacts/e2e-20261215/out/sql_reconcile.json) |
| UI 截图 | [`ui/so1002-350-evidence.png`](artifacts/e2e-20261215/ui/so1002-350-evidence.png)、[`ui/so1002-400-evidence.png`](artifacts/e2e-20261215/ui/so1002-400-evidence.png)、[`ui/e2e-bundle-350.png`](artifacts/e2e-20261215/ui/e2e-bundle-350.png)、[`ui/catalog-detail.png`](artifacts/e2e-20261215/ui/catalog-detail.png) |
| 浏览器原文 | [`ui/so1002-350-drawer.txt`](artifacts/e2e-20261215/ui/so1002-350-drawer.txt)、[`ui/e2e-bundle-350-answer.txt`](artifacts/e2e-20261215/ui/e2e-bundle-350-answer.txt)、[`ui/catalog-detail.txt`](artifacts/e2e-20261215/ui/catalog-detail.txt) |

## 9. 总体判定

本次本地联调证明：在真实 BFF、真实 DeepSeek、真实 A4/C2/Ontop/MySQL、
真实 D3 证据和真实授权下，F/G 运行期服务主链可以稳定完成 350/400 两档
业务计算并回读同一执行证据；A4 Context Bundle 在发布该工具的测试应用上
也真实被调用并进入回答。配置期资产发现、搜索、分页和 B2/B3 专业上下文
在测试授权下可用。

但“能跑通”不等于“全功能覆盖”：B1 配置期上下文超时、证据抽屉缺业务
限制、模型回答可能泄露内部 Bundle 字段、D3 缺 A5 修订、C2 错误分类
问题已分别以 #471–#475 跟踪；A1/B1 编制、B2/B3 真实执行、C1 A4 上下文、
C2 空/过滤/完整形状、多步计划、审计、生产身份和性能基准仍未覆盖或
仍被阻塞。它们应在后续修复/配置后按同一口径复验，不应被本次主链通过
结论覆盖。

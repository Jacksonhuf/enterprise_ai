# OntoExec

[认知资产工作台 V0.14 · D/E 与 F 接入开发提示词](../docs/07-optimization/asset-workbench/03_DE执行与F接入_Codex.md) · [三组协作入口](../docs/07-optimization/asset-workbench/README.md) · [可信集成边界](FG_INTEGRATION.md)

D（通用受控执行）+ E（固定认知服务）的可运行实现。

**一个进程、一个端口、一套页面**：控制台 / 手册 / 对话演示 / 三个 Mock 全部挂在 `8033` 上。
下游数据来自 A/B/C 的交付物（`create-database.sql` 转出的 25 张表）。

```
上游 F/G ──► D API ──► D1 校验 ──► D2 路由 ──► 适配器 ──► D3 证据
   ▲                    │
   │              G1 obligations 下推
   └── Result + evidence_ref

F / 业务系统 ──► E API ──► E-Runtime ──► D（多次）──► execution_ids[] / evidence_refs[]
                                ▲
                          下游 A/B/C（B1 本体 / B2 口径 / C1 数据 / C2 查询）
```

- **上游 = F / G**（应用与治理）：调用我们，给我们任务、身份与授权
- **下游 = A / B / C**（语义与数据）：我们调它，取本体、指标规则、业务库与语义查询

---

## 1. 跑起来

```bash
cd ontoexec
pip install -r requirements.txt
python run.py                     # http://127.0.0.1:8033
```

首次运行前显式初始化本地验证库：

```bash
python -m app.init_db
```

普通启动不自动建表或写seed；schema缺失时会拒绝启动。

首次启动自动完成：把下游 `create-database.sql` 转成 `data/upstream.db`（25 表 / 172 行）、
建平台库、生成 `assets.json` / `roles.json`、注册 5 个服务并发布。

**不需要再起别的服务。** Mock C2 / G1 / D 与对话演示都已挂在本进程：

| 地址 | 是什么 |
|---|---|
| `http://127.0.0.1:8033/console` | **验收台（主入口）**：7 个页签 |
| `http://127.0.0.1:8033/manual` | 手册：能力 / 架构 / 契约 / 接口 / 上下游 |
| `http://127.0.0.1:8033/demo` | 对话演示（模拟 F，也可在控制台「对话演示」页签用） |
| `http://127.0.0.1:8033/docs` | OpenAPI，可点着调 |
| `http://127.0.0.1:8033/healthz` | 健康检查 + 适配器模式 |
| `POST /mock/c2/v1/semantic-query` | Mock C2（给 F/G 联调） |
| `POST /mock/g/v1/decide` | Mock G1 |
| `POST /mock/d/v1/tasks` | Mock D（`payload.mock_case` 指定四种状态） |

环境要求：Python 3.10+（开发实测 3.13.2）。
依赖只有四个：`fastapi`、`uvicorn`、`jsonschema`、`httpx`。

---

## 2. 控制台（/console）

左侧栏可分模块导航，可收起；右侧是内容区。

| 分组 | 页签 | 作用 |
|---|---|---|
| 执行 | **单次任务（D）** | 构造任务 → 六项校验 → 执行时间线（每步人话 + 可展开）→ 证据 |
| 执行 | **服务调用（E）** | 选服务、看定义、调用、逐步看证据、依赖图 |
| 业务场景 | **供应链场景** | A 加急插单 / B 数量上调 / C 物料延迟 / D 产能瓶颈，逐步证据链 |
| 业务场景 | **对话演示** | 气泡对话 + 示例提问，显示走 E 还是 D、每次执行的证据 |
| 联调 | **联调总览** | 下游交付物哈希、25 张表、本次引用了什么 |
| 联调 | **下游资产** | 本体 28 类 / 54 关系 / 表结构与建表语句，支持模糊+精确搜索 |
| 治理 | **目录与影响** | 服务版本、发布矩阵、影响分析 |

单次任务页里还有「能力目录」：10 个指标 + 11 条规则，点一行自动填好能力/资产/payload。

---

## 3. 能力

### 五类执行能力

| 类型 | 说明 |
|---|---|
| `RELATIONAL_SEMANTIC_QUERY` | 按实体 + 条件取行；eq/ne/gt/gte/lt/lte/in |
| `BASIC_METRIC` | 10 个指标，覆盖 B2.2 全部 CALC |
| `BASIC_RULE` | 11 条规则，覆盖 B2.3 全部 RULE |
| `GRAPH_QUERY` | 订单→工单→工序→工作中心，最多 5 跳 |
| `DOCUMENT_RETRIEVAL` | 本地 10 篇语料，2-gram 打分 |

### 指标（B2.2）

| ref | 口径 | 编号 |
|---|---|---|
| `metric.inventory.available` | onHand + inTransit − reserved | CALC-004 |
| `metric.wc.daily_capacity` | standardCapacity × efficiency | CALC-001 |
| `metric.order.earliest_completion` | max(forecast_end) | CALC-003 |
| `metric.operation.duration` | setup + process×qty + queue + move | CALC-002 |
| `metric.wc.overtime_cost` | hours × overtimeCostRate | CALC-005 |
| `metric.order.priority_downgrade_cost` | qty × penaltyRate × max(0, days−阈值) | CALC-006 |
| `metric.supplier.lead_time` | standardLtDays × (1 + variability) | CALC-007 |
| `metric.order.completion_deviation` | 完工 − 承诺（天） | CALC-008 |
| `metric.supplier.delivery_score` | 0.5×准时 + 0.3×合格 + 0.2×(1−延迟/10) | CALC-009 |
| `metric.commitment.confidence` | 85 ± 调整项，夹在 [40,98] | CALC-010 |

### 规则（B2.3）

`rule.atp.can_commit`、`rule.moq.min_batch`、`rule.capacity.overload`、
`rule.vip.protect`、`rule.inventory.no_double_commit`、`rule.inventory.inbound_window`、
`rule.bom.alternative_allowed`、`rule.operation.no_skip`、`rule.material.shelf_life`、
`rule.overtime.cost_limit`、`rule.priority.downgrade_cost`

> 口径参考 `sharptoolbox/Onto-SupplyChain` 的 ATP 引擎（`backend/services/atp/engine.py`）：
> 置信度打分、成本项、齐套日期等逐项对齐。
> **缺数据时返回 `null` 并说明缺哪个字段，不填默认值**（如 `overtime_cost_rate`、`shelf_life_days` 当前为空）。

### 服务（E）

| 服务 | 步骤 | 用途 |
|---|---|---|
| `svc.delivery.commit-check` | 4 次 D | 能否按期交付 + 最早可承诺日 + 原因链 |
| `svc.scenario.rush-insert` | 5 次 D | 场景A 加急插单 |
| `svc.scenario.qty-increase` | 4 次 D | 场景B 数量上调 |
| `svc.scenario.material-delay` | 4 次 D | 场景C 物料延迟 |
| `svc.scenario.capacity-bottleneck` | 4 次 D | 场景D 产能瓶颈 |

一次服务调用 = N 次 D 执行 = N 份证据，`evidence_refs[]` 逐步对应。

---

## 4. 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/d/v1/validate` | 只校验不执行，六项逐条返回 |
| POST | `/d/v1/tasks` | 提交任务 |
| GET | `/d/v1/tasks/{id}` | 任务状态（不重跑） |
| POST | `/d/v1/tasks/{id}/replay` | 重放并比对摘要 |
| GET | `/d/v1/evidence/{id}` | 取证据 |
| GET | `/d/v1/capabilities` `/metrics` `/rules` `/assets` `/errors` | 目录类 |
| POST | `/e/v1/services` | 注册服务定义 |
| GET | `/e/v1/services` `/e/v1/services/{id}` | 服务目录 / 单个定义 |
| POST | `/e/v1/services/{id}/versions/{v}/invoke` | 调用 |
| POST | `…/publish` `…/deprecate` `…/retire` | 发布 / 弃用 / 退役 |
| GET | `…/versions` `…/graph` `/e/v1/releases` `/e/v1/impact` | 版本 / 依赖图 / 发布矩阵 / 影响分析 |
| GET | `/upstream/v1/status` `/ontology` `/relations` `/tables/{name}` | 下游材料与数据浏览 |
| POST | `/demo/v1/ask` | 对话（返回全部证据） |
| POST | `/admin/evidence/purge` | 按留存期清理证据；默认关闭，仅 `DE_ADMIN=1` 且 days 为 0–3650 时可用 |
| GET | `/healthz` `/dev/raw` | 健康检查 / 原始行核对（需 `DE_DEV=1`） |

完整请求/响应示例见 `/manual` 的「⑩ D 接口」「⑪ E 接口」。

---

## 5. 代码结构

```
ontoexec/
├── run.py                启动器
├── requirements.txt      fastapi / uvicorn / jsonschema / httpx
├── app/
│   ├── api.py            33 个路由 + 内置 Mock 挂载
│   ├── d1.py             校验与解析（6 项，逐条可解释）
│   ├── d2.py             能力路由（5 类）+ obligations 下推
│   ├── d3.py             证据（版本三元组 / 上游引用 / result_digest）
│   ├── d.py              D 门面（幂等 + 编排）
│   ├── e.py              E：定义 / 目录 / 发布 / 调用 / 影响
│   ├── adapters.py       MockC2 / Graph / Metric / Rule / Doc / G1 / G2
│   ├── adapters_http.py  HTTP 版 C2 / G1
│   ├── capabilities_ext.py  新增 7 指标 + 8 规则（B2.2/B2.3 补齐）
│   ├── resolver.py       按环境变量选 Mock 还是 HTTP
│   ├── upstream.py       解析下游材料、建库、本体/表浏览
│   ├── scenario.py       实体 → 表 → 列映射
│   ├── store.py          平台库（任务/执行/证据/服务/发布）
│   ├── contracts.py      JSON Schema 校验
│   ├── errors.py         8 类错误码
│   └── console.py        验收台页面
├── contracts/            5 份 schema + 样例 + validate.py
├── join/                 mock_c2 / mock_g1 / mock_d（已挂到 /mock/*）
├── demo/                 对话演示（已挂到 /demo）
├── data/                 platform.db / upstream.db / assets.json / roles.json
└── tests/                9 套验收
```

---

## 6. 测试

```bash
python tests/test_e2e.py                # 50  契约 / 8 类错误 / 权限下推 / 幂等 / 证据
python tests/test_scenarios.py          # 155 SC-001…024 场景用例（含黄金值）
python tests/test_module.py             # 24  依赖图 / 影响分析 / 退役 / 脱敏
python tests/test_partial.py            # 16  四种状态（含 PARTIAL 两个来源）
python tests/test_console.py            # 30  校验清单 / 重放 / 原始数据闸门
python tests/test_demo.py               # 13  对话客户端两条路径
python tests/test_join.py               # 10  HTTP 适配器与 Mock 一致性
python tests/test_capabilities.py       # 63  10 指标 + 11 规则（含缺数据不臆造）
python tests/test_scenario_services.py  # 37  四个 ATP 场景端到端
```

合计 **398 条断言**，全部跑在下游真实数据上。

---

## 7. 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `DE_HOST` / `DE_PORT` | 127.0.0.1 / 8033 | 监听地址 |
| `DE_C2_MODE` / `DE_C2_URL` | mock / — | `http` 时必须显式配置 URL，无本机默认地址 |
| `DE_G1_MODE` / `DE_G1_URL` | mock / — | `http` 时必须显式配置 URL，无本机默认地址 |
| `DE_DEV` | 0 | `1` 时开放 `/dev/raw` 原始行核对 |
| `DE_DATA_DIR` | ./data | 平台库、下游库目录 |
| `DE_CONTRACTS_DIR` | ./contracts | schema 与样例 |
| `DE_UPSTREAM_DIR` | 方案材料/交付设计/联调测试 | 下游材料目录 |
| `DE_EVIDENCE_RETAIN_DAYS` | 30 | 证据留存天数 |
| `DE_MASK_FIELDS` | 见下 | 额外脱敏字段 |
| `DE_DOCS_DIR` | 方案材料目录 | `/manual` 读取位置 |

### 接真实下游

```bash
# 下游 C2 + 上游 G1
DE_C2_MODE=http DE_C2_URL=http://shj-host:8080 \
DE_G1_MODE=http DE_G1_URL=http://hfj-host:8080 \
python run.py
```

`http` 模式缺少 URL、模式未知或 URL 含 userinfo/query/fragment 时启动失败，
不会静默退回 Mock 或发送到本机默认端口。

```bash
# 不接外部服务、但想验证 HTTP 链路：指向自己挂的 Mock
DE_C2_MODE=http DE_C2_URL=http://127.0.0.1:8033/mock \
DE_G1_MODE=http DE_G1_URL=http://127.0.0.1:8033/mock \
python run.py
```

`GET /healthz` 的 `adapters` 字段会回显当前模式。

本地Prometheus/OpenMetrics抓取可使用：

```bash
curl 'http://127.0.0.1:8000/healthz?format=prometheus'
```

不带`format`时仍返回原JSON。Prometheus文本只包含固定健康、outbox重试、
审计outcome积压和关键存储gauge，不包含事件正文、路径、凭据或异常文本。
健康降级或outbox不可读时HTTP返回503。

`outbox_oldest_pending_age_seconds` 表示最老待投递事件从 `occurred_at` 到采样时刻的
整秒数，包含可立即重试和等待退避的事件，已耗尽重试的事件单独计数。没有待投递事件时为
0。若旧记录缺少带时区的有效时间，或事件时间晚于采样时刻，`outbox_pending_age_unknown`
记录这类待投递事件的数量，最老年龄在 JSON 中返回 `null`，Prometheus 文本省略该指标。
Prometheus 指标使用 `cognara_de_` 前缀。年龄来自单实例队列快照。

---

## 8. 已经落地的关键点

- **D1 是闸门**：六项校验逐条带具体值，不过不进 D2；`/d/v1/validate` 永不抛错
- **契约即代码**：入参/出参都过 JSON Schema；payload 里出现 `sql/cypher/sparql/script` 直接拒
- **obligations 下推**：G1 给的行级过滤合并进查询条件，不是门口拦一下
- **证据独立**：`execution_id` 关联，含步骤、规则命中、版本三元组、下游引用、`result_digest`
- **可复现**：同 `task_id` 幂等；`replay` 比对摘要
- **E 走 D**：一次服务调用产生 N 个 D 执行，证据链连续
- **缺数据不臆造**：拿不到的字段返回 `null` 并写明 `missing`

---

## 9. 已知限制（P0）

1. C2 是本地 Mock（直接查下游 SQLite），未走真实 IR 编译
2. G1 / G2 是 Mock（roles.json / JSONL）
3. 图关系写死 3 种；文档检索是 2-gram 打分，不是向量检索
4. `work_center_shifts` / `setup_matrix` / `maintenance_schedule` 三张表无数据，产能只能按日算
5. `overtime_cost_rate`、`shelf_life_days` 为空 → 相关 3 项返回 `null`
6. 单进程 SQLite，不支持水平扩展；写操作与 Tier1 生成未开放

---

## 10. F/G 联调进程（`app.fg_api`）

`make dev-de` / `uvicorn app.fg_api:app` 时可用下列环境变量（验证集，非生产语义）：

| 变量 | 作用 |
|---|---|
| `DE_FG_VALIDATE_DELAY_MS` | 服务执行前可选 sleep，用于 in-flight cancel 窗口测试 |
| `DE_FG_ASYNC_ABORT=1` | in-flight cancel 写协作式中止信号；配合上项可在延迟中真实退出 |
| `DE_FG_ASYNC_TASKS=1` | 启用 `POST/GET /internal/v1/async-tasks` 异步服务执行队列 |
| `DE_FG_ASYNC_POLL_MS` | 轮询建议间隔（默认 200） |
| `DE_FG_URL` / `DE_FG_DOWNSTREAM` | F/G 回调与下游模式（`rules` / `integrated`） |
| `DE_ADMIN=1` | 显式启用服务定义/发布/弃用/退役及证据清理写接口 |

---

同步与异步共用的本地JSON执行日志现在要求独占 `DE_DATA_DIR`（Linux使用flock，
Windows使用非阻塞字节锁），即使
`DE_FG_ASYNC_TASKS=0` 也只允许一个F/G联调运行实例。已接收但尚未退出的同步请求和
异步worker继续持有租约，不能在旧工作仍执行时恢复日志；多worker/多实例需关系存储方案另验收。
关闭异步运行时时最多等待已受理worker 6秒；未在期限内退出的worker继续持有数据目录锁，
阻止新实例提前接管，而不是把仍在执行的任务误判为中断。

启动后，原同步RUNNING及无状态旧记录转为INTERRUPTED；执行异常保留UNCERTAIN。
两者均不证明远端未执行：同原键服务重提409，原目标取消409且不发送中止信号；
可信完成缓存仍可返回原结果和完成后NO_OP。日志损坏时启动失败并保留原文件，不能删除
日志来“解锁”；需人工核实原执行。完整约定见 `docs/development/fg-ae-contracts.md`。

直接D请求同样在handler前记录认领；只有FGX-14完成缓存落盘后才清除。异常、非200或缓存
保存失败保留未知记录并阻止原键重派发，即使D平台库已经产生执行结果也不自动重跑。
内部请求ID不是D3执行ID，不能拿它发起执行取消。指标首次派发和缓存返回均复核
asset.context.read；服务与直接执行的完成缓存写入在同进程内互斥。

本地关键状态可使用固定清单快照：

```bash
python scripts/fg_local_snapshot.py create \
  --data-dir /path/to/de-data \
  --platform-db /path/to/de-data/platform.db \
  --business-db /path/to/de-data/upstream.db \
  --output /path/to/new-snapshot

python scripts/fg_local_snapshot.py verify \
  --snapshot /path/to/new-snapshot

python scripts/fg_local_snapshot.py restore \
  --snapshot /path/to/new-snapshot \
  --data-dir /path/to/de-data \
  --target-platform-db /path/to/restored/platform.db \
  --target-business-db /path/to/restored/upstream.db \
  --confirm
```

快照包含完成缓存、context receipt、outbox、取消/中止及执行恢复JSON；可选通过
`--platform-db`和`--business-db`分别加入平台/业务SQLite一致性备份。不包含证据文件
或密钥。恢复前验证全部文件摘要和SQLite完整性；快照缺失文件不会删除目标现有文件。
恢复会先暂存全部组件并备份现有目标；常规替换异常按逆序回滚。进程崩溃/断电仍不是
跨存储原子事务，生产备份/PITR仍需按R21专项执行。

## 11. 相关文档

| 文档 | 内容 |
|---|---|
| `方案材料/…/19_手册_20261121.html` | 17 页签：能力 / 架构 / 契约 / 接口 / 上下游（在线 `/manual`） |
| `方案材料/…/09_验收台使用指南_20261115.html` | 怎么核校验、证据、原始数据（截图版） |
| `方案材料/…/12_联调汇报_20261121.html` | 开会用单页 |
| `contracts/` | 5 份 JSON Schema + 样例 + `validate.py` |

# F/G 工作台网关与 G 授权（V0.14.1）

状态：CANDIDATE。关联 #478、#491。可信宿主装配由 ABC 在 #487 承接，正式审核与来源证明在 #488 承接。

## 路由

浏览器统一调用 `/api/v1/cognitive/workbench/v1`，完整清单、请求结构、所需动作和调用模式见 `contracts/api/fg-workbench-v0.14.1.openapi.json`。

| 网关分组 | ABC 路径 | 调用模式 |
| --- | --- | --- |
| `/catalog`、`/versions`、`/references`、`/drafts` | `/api/workbench/v1` | DIRECT |
| `/models` | `/api/b1/workbench`，`/models/discover` 对应 `/api/b1/model-discovery` | DIRECT |
| `/terms` | `/api/b2/workbench/terms` | DIRECT |
| `/metrics`、`/rules` | `/api/b2/workbench/metrics`、`/api/b2/workbench/rules` | DELEGATED |
| `/knowledge`、`/methods` | `/api/b3/workbench/knowledge`、`/api/b3/workbench/methods` | DELEGATED |
| `/resources` | `/api/c1/workbench` | DELEGATED |
| `/mappings` | `/api/a5/workbench` | DELEGATED |

- 只转发白名单内的 POST 操作，专业操作不接受查询参数。
- 全部操作向 ABC 发送 `X-Workbench-Profile: 0.14.1`，透传 `X-Request-ID` 和 `Idempotency-Key`。
- 透传 ABC 的 200、400、401、403、404、409、413、422、503，映射组另透传 429、504。写操作结果无法确认时返回 `COMMIT_UNKNOWN`，调用方用原键和原内容重试。宿主未挂载该路由时返回 503 `UNAVAILABLE`。
- ABC 的正式指标、规则读取不含 `allowed_actions`。网关按 G 的 `draft.revise` 授权补上 `read`、`revise`，仅供界面使用，保存时仍重新授权。
- `GET /access` 返回当前用户持有的动作，仅供界面提示。管理员额外得到可授予的动作和组合。

## 可信身份

网关不再转发用户 Bearer，改为签发 5 分钟有效、专用于工作台的委托，放在 `Authorization: Bearer` 中。该委托使用独立派生密钥，与其他委托互不通用。

DELEGATED 调用的应用身份由 `FG_WORKBENCH_APPLICATION_ID` 指定。正式宿主未配置时，这类调用返回 503。

宿主用服务凭据调用 G 内部接口，委托放在 `X-Delegation-Token`：

| 接口 | 请求 | 响应 |
| --- | --- | --- |
| `POST /internal/v1/workbench/introspect` | `{}` | `active`、`tenant_id`、`actor_user_id`、`display_name`、`mode`、`application_id`、`operation`、`request_id`、`expires_at` |
| `POST /internal/v1/workbench/authorize` | `subject`（`USER` 或 `APPLICATION`）、`action`、`resource`、`scopes` | `decision`（`ALLOW` 或 `DENY`）、`decision_id`、`policy_revision` |
| `POST /internal/v1/workbench/consent` | `consent` | `valid`、`intent` |

ABC 的 `PolicyProvider.grant` 不带 evidence，宿主须在请求上下文中绑定当前委托，并按主体分别询问 G。`Security.grant` 的参考写法见 `scripts/fg_workbench_fixture_host.py`。

## G 授权

授权沿用 `POST /api/v1/cognitive/governance/grants` 和 `DELETE /api/v1/cognitive/governance/grants/{id}`，`resource_type` 为 `WORKBENCH`，`resource_id` 为选择器，`scope` 与主体的数据范围一致。主体可以是用户、用户组或工作台应用。

- 默认拒绝。按 Q1，同租户有效主体共享 `draft.read`、`draft.save`。
- DELEGATED 调用要求用户和应用两侧都获授权。
- 撤权对已签发的委托立即生效。
- 选择器 `*` 覆盖本租户全部对象。其他选择器覆盖自身及其下级，例如 `domain/supply`、`b1/model/supply/m`。同一请求中同族的其他对象也必须被覆盖。
- `c1.credential.read`、`c1.credential.use`、`c1.bind`、`c1.tables`、`c2.fact.read`、`c2.result.read` 只接受精确选择器。
- 指标发布和读取需要 `c2.fact.read` 或 `c2.result.read`。每个数据范围须精确授予；计划选择器在发布时才生成，管理员可显式授予 `c2/plan/*`（事实）或 `b2/metric/*`（结果），数据范围仍逐个校验。

| 组合 | 用途 |
| --- | --- |
| `workbench.reader` | 读取正式资产及其引用 |
| `workbench.author` | 新建、修订、术语查重 |
| `workbench.source_picker` | 选择映射和资源结构，读取带来源的正式指标 |
| `workbench.publisher` | 以上全部，加发布、审核、登记和激活 |
| `workbench.data_reader` | 查看 C1、A5、C2 |
| `workbench.data_admin` | 维护数据源和映射候选 |
| `workbench.data_publisher` | 发布、撤销映射并启用 C2 |

组合只接受 `*`。需要按对象收窄时逐个授予动作。

开发宿主（`--demo`）在主体对某动作没有任何授权记录时提供默认值：构建角色和工作台应用持有全部动作，普通演示用户持有 `workbench.author` 和 `workbench.source_picker`。正式宿主没有默认值。

每次调用写入审计 `workbench.<operationId>`。写操作和取数操作中放行的敏感动作另记 `workbench.allow.<action>`。审计不含正文和凭据。

## A5 确认

浏览器向 `/mappings/execute` 提交 `{intent, selections}`，`expires_at` 不超过 15 分钟，携带 `consent` 的请求被拒绝。网关生成绑定调用方和意图的 `consent`。宿主的 `IntentAuthority.resolve` 调用 `/internal/v1/workbench/consent`，用返回的 `intent` 构造 `PublishIntent`。

## 本地联调

```bash
export COGNARA_SERVICE_TOKEN=<本地随机值>
(cd backend/platform && ABC_BASE_URL=http://127.0.0.1:8090 go run ./cmd/cognara-dev --demo) &
python scripts/fg_workbench_fixture_host.py --port 8090 --g-url http://127.0.0.1:8080 &
python scripts/smoke-fg-workbench.py
```

夹具运行真实的 ABC 工作台服务和 D 的能力检查，存储、审核、来源证明和 Ontop 均为模拟。通过只说明 F/G 与 ABC 接口可对接，不代表真实组件验证通过。

## 前端专业编辑（#492）

`GET /access` 显示已连接，且当前用户在对应调用模式下持有 `draft.formal.read` 或 `draft.create` 时，业务术语、业务指标、业务规则和 B3.1、B3.3–B3.5 知识改用专业页面。其余情况沿用目录页面。字段取自 V0.14 契约，#476 的评审结论可能调整字段和排版。

- 列表合并 `/search` 与 `/drafts`。业务域来自 `/models/discover`。
- 工作稿地址为 `/assets/{kind}/drafts/{draft_id}`。正式版本地址带 `v`、`lr`、`digest`，按精确版本回读。
- 保存、编辑、发布按钮依据 `allowed_actions`。结果未确认的写操作用原键和原内容重试。
- 规则可把指标的必填参数和维度绑定到规则输入。维度来自该指标精确版本的 `binding.filters`。
- 页面支持一层 AND/OR/NOT 组合和六种比较符。嵌套条件、子规则、存在判断等其他结构原样保留，只读展示。
- 术语、指标、规则的历史版本只能看到版本记录，知识的历史版本可回读全文。

## 前端数据与映射页面（#493）

`GET /access` 显示已连接，且当前用户在 DELEGATED 模式下持有 `c1.catalog` 或 `a5.catalog` 时，数据管理和数据映射改用工作台页面。其余情况沿用目录页面。

- 数据管理分数据源、数据表与视图、图数据、文档四类。资源地址为 `/data/sources/items/{resource_id}`。读取所需的修订号从 `/resources/catalog` 取得。
- 没有 `c1.physical` 或 `c1.credential.read` 时只显示目录信息。
- 映射编辑支持关系映射（对象、标识列、属性、关系）和图映射（一条关系及属性）。已有的筛选条件、关联和备注原样保留。
- 发布前调用 `/mappings/verify`，用户确认后提交 `/mappings/execute`。结果未确认时用同一 `operation_id` 重试。
- C2 运行键中的 `asset_id` 取自 `/models/versions`，因此数据角色需要 `b1.list_versions`。
- `/mappings/catalog` 不含发布和运行状态，列表逐项读取，并发 4。
- 数据源或资源产生新修订后，A5 拒绝读取引用旧修订的映射，页面提示原因。

夹具加 `--acceptance` 启动时准备 32 项资产、4 个来源、50 项资源、31 项映射和 3 组 C2 运行配置。

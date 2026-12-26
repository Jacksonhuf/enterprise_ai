# B1 工作台提供方接口 · P2-1 至 P2-3

适用 ABC 可信宿主。Go 负责浏览器入口和转发，F/G 维护公共契约。保留 [J04 现有七项](../../../docs/07-optimization/asset-workbench/接口核查与联调说明.md#L31) 和 P1 业务经验协议。B1 版本是字符串，允许 `1.2.0`。请勿将其转为 B3.1 的整数修订。

## 装配及约束

在 [build_abc_providers](../backend/src/cognitive_platform/abc_provider.py) 传入 `model_workbench=ModelWorkbenchDependencies(connect, tenant_for, owner_display, audit)`。依次提供 B 工作稿表的元数据库连接工厂、从可信凭据取当前租户的函数、受权责任人显示名函数和同步审计接收端。沿用已有 B1、A1、A6 专业连接、责任主体目录、G1 身份策略、审核授权验证器及可信宿主 Bearer 验证。通过 [compose_api](../backend/src/cognitive_platform/composition.py) 挂载。未显式配置时不注册以下九项，不依赖 P1 的 B3.1 适配器或 A5 的映射状态。

- 统一 POST，前缀 `/api/b1/workbench`，请求为 JSON。每次传唯一 Bearer 与 `X-Request-ID`（可省略并由服务端生成，至多 160 字符）。响应 `Cache-Control: no-store`。B1 不要求 B3.1 的协议头。
- 保存和发布必须传 `Idempotency-Key`，长度 1–128，每个操作独立。结果未知时保留原键和原体重试。审核使用精确包、预期审核修订与可信主体防重。操作权限每次由后端复核。
- 本文各请求均拒绝额外字段、显式 null、伪造身份、权限、状态和审核证明。按钮上的「已核对模型内容」只表示用户确认意图。审核与生效分别产生 B1 和 A6 记录。

## 调用顺序

| 操作 | 请求 | 成功响应与前端处理 |
|---|---|---|
| `/save` | 首次传 `kind=B1_MODEL`、`domain` 和非空 `name`。可传 `description`（最多 2000 字）、`model`、成对的 `version` 与 `digest` | `draft_id, draft_revision, display_status=PENDING, allowed_actions, issues, request_id`。缺少模型键、版本或摘要允许保存。保存成功退出编辑并回读 |
| `/drafts` | `domain` | 当前租户该域的待生效工作稿，含 `can_create` 和 `items`。创建权不影响同租户协作 |
| `/read` | `draft_id` | 稿号、工作修订、名称、域、类型、整体说明、责任人显示名、基准代次、状态、动作和缺项。授权后可见已关联模型包；无权者仅收到 `package_redacted=true` 和可见的基本信息 |
| `/versions` | `domain, model`，可传 `after` | `name, asset_id, owner_display, lifecycle_revision, items, next_after`。每页最多 20 个版本，按确切包权限过滤。每项含版本、摘要、成员名/字节数/摘要、校验、技术状态、审核修订和结果、业务三态。已发布的工作台版本按权限附整体说明 |
| `/review` | `draft_id, expected_draft_revision, digest, expected_review_revision, outcome`。首次审核修订填 0，后续使用版本目录返回值。结果限 `APPROVED / REJECTED / CHANGES_REQUESTED` | 返回包定位、摘要、结果、审核修订、审核时间及尝试 ID。同一人在同一预期修订重试同一结果，最新决定一致时不重复追加。不同决定或其他人抢先提交时刷新后核对 |
| `/publish` | `draft_id, expected_draft_revision` | 返回 `request_id, display_status=EFFECTIVE, lifecycle_revision` 和 `selector={asset_id,domain,model,version,digest}`。按精确版本回读，刷新待生效和正式版本列表 |

### 保存与换版示例

三字段保存可发生在导入前。导入继续调用 `POST /api/b1/model-imports`，传域、模型键、名称、版本及 `members[{name,content_base64}]`。按现有契约提交 1–16 个 .ttl 文件，单个不超过 512 KiB，原始包不超过 2 MiB，Base64 与 JSON 请求整体不超过 3 MiB。跨域解析使用显式 `targets`。同版同内容复用原记录，同版异内容拒绝。返回 `created, digest, validation, technical_status` 等。登记成功但解析失败时，可使用原模型键与名称重新导入修正后的文件。

导入成功后在 `/save` 关联刚获得的版本及摘要。示例标识仅用于说明。已有稿带回当前工作修订；首次保存无稿号时省略稿号和工作修订。

```json
{
  "kind": "B1_MODEL", "domain": "supply", "name": "供应链业务语义模型",
  "description": "描述生产、订单和物料之间的业务关系。",
  "model": "supply-chain", "version": "1.2.0",
  "digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "draft_id": "11111111111111111111111111111111", "expected_draft_revision": 1
}
```

- 编辑正式模型的新包时，首次保存使用 `asset_id` 和 `expected_lifecycle_revision` 代替稿号及工作修订，沿用 A1 责任人。已有待生效稿则从该稿继续编辑。工作修订、包版本、审核修订、生命周期代次相互独立。
- 保存按完整基本信息提交，未提供说明时默认为空。已关联包时省略模型键、版本和摘要三项会沿用原定位，便于无目标权限的同事继续编写整体说明。需要换包时提交同一模型键及另一确切候选版本。不可覆盖、改绑已生效或历史版本。已登记的模型键、域和模型名遵循现有专业登记约束。
- 只修改属性、关系或对象结构时，由外部建模工具导出新包。B1 工作台不提供对象级术语编辑。B2.1 管理业务术语及别名。

### 一次点击发布

1. Go 有未保存内容时先完成导入和保存，未改动时复用当前稿。任何失败立即停在当前步骤，保留输入。导入成功但关联失败时可从版本列表重新选择原包。
2. 有审核权且明确确认本次审核时，Go 按该包当前审核修订提交审核。已审核通过可复用有效证明，没有审核权限时不可代为通过。退回、拒绝或要求修改时不得自动重提为通过。
3. G 核实 `b1.review` 时的主体、精确包、摘要、审核修订和时间，为既有 `ReviewerAuthorizationVerifier` 提供可核验记录。审计接收端收到这些关联字段。该回调本身不能替代可信证明。后端单独核验 `draft.publish`、A1 登记或读取、A6 生效、原始包完整性、专业审核和预期代次。
4. 只有生效回执可触发“已生效”提示。进入数据映射为可选导航，传精确包定位，A5、C2 分别管理自己的发布和激活。

## P2-2 三栏浏览

`POST /api/b1/workbench/browse` 由 Go 代理。复用 P2-1 的可信宿主、Bearer 和请求 ID。只读，无幂等键，无数据库迁移。旧版 `version-browser`、`version-graph`、`version-references`、`version-comparison` 继续可用。该接口提供专业模型声明，消费生效状态另查 `/versions`。

### 请求与选择规则

下例查看生产工单的计划数量。域、模型键及示意摘要须替换为当前用户获准浏览的包定位。首次打开可省略所有选填项。

```json
{
  "domain": "supply", "model": "supply-chain", "version": "1.2.0",
  "digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "center_iri": "urn:enterprise-cognitive-platform:supply-chain#ProductionOrder",
  "property_iri": "urn:enterprise-cognitive-platform:supply-chain#planned_quantity",
  "graph_page": 0
}
```

| 输入 | 约定 |
|---|---|
| `domain, model, version, digest` | 四项必填。使用导入回执或版本目录中的精确值。版本保留字符串，摘要为 64 位小写十六进制 |
| `center_iri`、`property_iri` | 点对象只传中心，点属性或关系同时传所属中心及选中项。仅列本类或直接父类声明的属性和关系。属性选择不会改变图的中心 |
| `query` | 最长 160 字符。按对象 IRI 和所有语言的 TTL 标签搜索，匹配属性或关系时列出其声明所属对象。新搜索清空旧选中项和页码。无匹配时返回空树，图与详情均为 null |
| `class_page, property_page, unassigned_page, graph_page` | 从 0 开始。树、属性、未归属属性分别每页 50 条，选中项自动定位到所在页，翻页时省略对应选中项。图每组 4 条。未指定中心时使用该页首个对象。切换对象重置属性和图页码 |
| `peers` | 可选，最多 31 个不同的外域包，每个都含四项必填的精确定位。只使用导入时固定的引用，所有指定版本共同鉴权。无须跨域时省略此字段 |

### 响应与三栏联动

同一次事务核对包摘要并读取索引及受权跨域引用。各列表以 `items, total, page, page_size` 分页。界面应整体更新三栏，切版时清空旧内容，忽略晚到的旧请求结果。

| 返回 | 交互 |
|---|---|
| `package` | 本次精确包定位。与 `detail.iri`、`detail.kind` 一起展示来源。请勿按同名节点拼接 IRI |
| `tree.classes, tree.center_iri, tree.parents, tree.properties` | 选中高亮、展开和定位。子项含名称、IRI、类型、声明来源 `declared_on`、是否来自直接父类 `inherited` 及建模标记。显示时区分数据属性和对象关系 |
| `tree.unassigned` | 在树下单列未指向本包具名对象的属性，包含名称、IRI、类型、定义域、值域、说明和建模标记。没有可展开对象时列表仍可用。不得归入任意对象 |
| `graph.center, graph.items` | 以对象为中心。每条返回 `direction`（OUTGOING、INCOMING、SELF）、`relation`（关系名、IRI、声明包、建模标记、多端点标记）、`node`、`status` 和 `open`。自环只返回一次。多端点是声明的可视化，不能据此断言唯一业务路径或基数 |
| `detail` | 当前对象或选中属性的 `name, kind, iri, description, domains, ranges, endpoint_names, superclasses, restrictions, modeling_status`。优先显示中文 TTL 标签或说明，标签缺失回退 IRI。所属对象和值域使用原 IRI 及可用的本地名称。约束为中心类已索引的显式限制，选属性时只列其相关项。未声明的值域保持空数组 |
| `detail.relations` | 当前中心的业务关系链接，每页 20 条，对应连续 5 组图。选中属性时仍保留中心对象的关系。对象主要属性从 `tree.properties` 的 DATATYPE_PROPERTY 项展示 |

**换包规则**　前端从版本目录取得真实包标识。树、图和详情不依赖行业名称、特定 IRI 前缀、固定根节点或文件名。每个版本重新选择对象，先清空上一版本的定位与分页。类取自已索引的具名 `owl:Class` 或 `rdfs:Class`。对象和属性用完整 IRI 区分，中文标签优先，其次使用其他可用标签，无标签显示完整 IRI。缺少描述或值域时标明「模型未提供」。

- `OBJECT_PROPERTY`、`DATATYPE_PROPERTY` 分别表示明确声明的对象关系与数据属性。只声明 `rdf:Property` 时保留 `PROPERTY` 类型。有且只有一对已声明的本地类端点时可在图中展示方向，不据此生成 OWL 绑定。对同时声明通用和专业类型的同一项按专业类型展示一次。
- 未声明具名定义域、未找到本地所属类的字段进入 `unassigned`。外部占位类不作浏览中心。来源模型已声明的属性保留原始建模标记。匿名类、完整推理、自由文本抽取和实例数据建模不属于此接口。
- 关系图只取当前中心的一跳声明。直接父类的字段在树中标明来源；不将父类关系复制成子类直接声明。搜索匹配对象时仍以完整模型解析邻居，不受当前树页或搜索条件截断。

**跳转与返回**　LOCAL 和 RESOLVED 的 `open` 可直接作为下一次浏览请求体。跨域跳转携带来源包供反向查询。F/G 在切换前保存原请求、页码和滚动位置，返回时用原请求重新鉴权。UNRESOLVED 与 AMBIGUOUS 均不提供跳转，不根据同名对象补全。目标不可见时只展示源包已有信息。多候选仅在所有候选均在授权范围时标明歧义。

**异常处理**　非法选择器或页码 400，登录失效 401，任一显式指定版本无权限 403，包、对象或属性归属不匹配 404，版本摘要冲突 409，索引或服务不可用 503。不要沿用旧图或自动跳转到最新版本。

## P2-3 通用语义引用

两个只读 POST 沿用本文前缀、认证、审计和错误格式。仅 ABC 提供方增量，P1 的 `/references/search` 和根契约 0.14.0 保持原样。[严格输入模型与校验](../backend/src/cognitive_platform/domains/b_cognition/b1_references.py) · [可执行请求样例](../backend/tests/contract/test_p2_b1_references.py)。

| 操作 | 请求和结果 |
|---|---|
| `/reference-candidates` | 首次传 `domain, model, version, digest, position`，返回对象 `{name,target}`。把所选 `target` 原样传作 `start`，获取字段 `{name,field,datatype,...}` 或关系 `{name,target_name,step,...}`。选择关系后把 `step` 追加到 `steps` 再请求，保留原始 `start`。每次复验已有路径 |
| `/validate-reference` | 同一根包、位置、范围和路径，必传 `start`，取字段时再传 `field`。不传分页、搜索或候选中的展示字段。返回 `valid, issues, bounds, cardinality`，字段另有 `datatype`。只证明本次语义检查结果，不发放执行凭据 |

- 根包取自已生效的版本目录。另可传 `peers`，最多 31 个明确的外域包，每项包含同样四个定位字段。每个对象、关系和字段都使用 `{source:"B1",domain,model,version,digest,iri,kind}`。IRI 必须完整，版本为字符串。此处不传标注修订。
- `steps` 最多 8 跳。每项包含 `relation`、`direction`（OUTGOING 或 INCOMING）、`target`（到达的类）。入向时关系仍使用声明方的精确版本。只认原导入唯一绑定，隐藏其他候选不能消除歧义。
- 候选专用参数有 `query`（至多 160 字）、`offset`（默认 0）、`limit`（1–100，默认 20）、`kind`（首层 CLASS，进入对象后 DATATYPE_PROPERTY 或 OBJECT_PROPERTY）。响应 `items,total,offset,limit`。先授权再计数切页。按标签和完整 IRI 匹配，首层也可按本类直接声明的已授权字段查找。方向、字段、版本或权限变化后从第一页重取。
- `position` 表示当前输入用途。subject 只选对象，relation 以关系结束，reference 可引用对象、关系或属性。measure、time、dimension、condition 可沿关系导航，必须以属性结束。measure 仅数值，time 仅日期时间类。可传 `expected_type` 精确限制 integer、decimal、string、boolean、date、dateTime、time，或用 number 接受整数、十进制及浮点。仅对已识别的 XSD 声明做类型判定。通用 RDF 属性可浏览，正式引用仍遵守现有三种 kind。
- 后四个输入位置默认 `multiplicity=SINGLE`，其他位置默认允许集合。专业表单明确支持集合时可指定 COLLECTION，需保留作者选择、集合量词或聚合策略。禁止失败后自动改用集合。后续专业写入方须从真实字段重新确定位置、类型及单值要求，重新校验完整引用。
- `bounds` 按路径顺序逐跳列出，若选了字段再追加字段自身。SINGLE 表示至多一个，MULTIPLE 表示存在多值证据或上限允许多个，UNKNOWN 表示没有单值证明。CONFLICT 和 FORBIDDEN 表示约束矛盾或上限为零。整体 `cardinality` 优先显示阻断项。候选中关系的结果只针对当前路径，度量等仍需选择末端字段。
- HTTP 200 仍须检查 `valid`。类型问题为 UNKNOWN_TYPE、TYPE_MISMATCH。基数问题为上述状态加 `_CARDINALITY`。未知或多值不能用作单值，矛盾和零上限两种模式均阻断。非当前生效包或摘要冲突返回 409，错域、断链、反向伪造、不可见单元等统一 422 UNRESOLVED_REFERENCE。授权丢失时保留脱敏占位，不回显旧标签或回退其他版本。
- G1 沿用 B1 精确版本读取、A1/A6 查读和 `draft.reference` 对租户、目标与位置的校验。G 提供身份、授权和审计，Go 转发，F 维护输入点与路径选择。ABC 不从浏览器接收授权依据。A5 映射、业务量纲、集合算法、实际数据覆盖均另行验证。

下例沿用页面所选包和候选项，两个同名关系也按服务端返回的整项区分。三个请求均由 Go 代理。

```javascript
const scope = { ...selectedPackage, position: "measure", expected_type: "number" }
const objects = await post("/reference-candidates", scope)
const path = { ...scope, start: selectedObject.target, steps: selectedSteps }
const fields = await post("/reference-candidates", { ...path, kind: "DATATYPE_PROPERTY" })
const check = await post("/validate-reference", { ...path, field: selectedField.field })
```

## 失败与恢复

返回 `{request_id,error:{code,message,issues?}}`。沿用 B1 原导入接口自己的错误响应和校验诊断。

| HTTP | 处理 |
|---|---|
| 400、413 | 核对字段、版本定位和大小，禁止用空值或缺省值伪造包 |
| 401、403、404 | 会话失效、动作拒绝或对象不可见。清理不可见内容，禁止使用缓存继续写 |
| 409 | 稿、包、模型名、审核修订、生命周期或幂等冲突。回读确认，禁止静默覆盖 |
| 422 | 按缺项补包，或核对 `B1_APPROVAL_REQUIRED`、`REVIEWER_AUTH_UNVERIFIED`、`B1_VALIDATION_REQUIRED`、`SOURCE_INTEGRITY_ERROR`。保持原有效版 |
| 503 | 状态不确定时不推断待生效。保存与发布结果未知使用同键原体查证。审核先读回确切版本最新决定，再决定是否重试 |

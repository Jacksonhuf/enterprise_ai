# C1 资源工作台提供方 · P4-1

J07 / F09 / L06。ABC 内部 HTTP 增量，独立于根协议 0.14.0。Go 路径、Vue 页面、生产身份与授权均未接入。仅在宿主显式装配后提供服务。[严格请求模型](../backend/src/cognitive_platform/domains/c_resources/c1_inputs.py) · [提供方](../backend/src/cognitive_platform/c1_workbench.py) · [HTTP 验收](../backend/tests/contract/test_p4_c1_workbench.py)

[本机 ABC 验收](../docs/07-optimization/workbench-v0.14/P4-1-mysql.md)已逐项请求以下 10 个接口。联调建议先用同名但不同库的表验证选择隔离，再测试停用、重新启用和权限撤销。两张表的 native_digest 可以相同，digest 不能互换。Go 应保留原始状态码、error.code 和请求号。G 提供正式身份、范围和审计，不能使用本机验证身份及测试标识。

## 调用和版本

全部使用 POST `/api/c1/workbench` 下的 JSON 路由。Bearer 由宿主验证并还原用户和应用或 Agent 的委托双身份，不接受正文自报身份和范围。可带 X-Request-ID。禁止 URL 参数、重复 JSON 键和未知字段。响应 no-store。ID 由可信调用方在新建前分配，1–64 位，首位字母或数字，其余可含点、短横线、下划线。权限必须覆盖所属租户和准确 ID。数据库内 ID 全局唯一，租户不能自行抢占他人的 ID。

- 来源键为 source_id、source_revision。资源键再加 resource_id、resource_revision。修订为正整数。目录资源行配合来源目录取得双修订，详情和结构按双修订回读。
- 新增省略 expected_revision，编辑时传正在编辑的来源或资源修订。资源编辑另传目标来源修订。保存采用完整替换，类型不可原地变更。写成功返回 request_id、对应 ID 与新修订。未提供跨请求幂等日志，重试前按 ID 刷新目录并回读，禁止自动覆盖。
- 查询目录仅返回获权业务摘要。查看或编辑物理详情另行授权。连接启停独立于登记、结构存在和业务数据可读性。已停用可回读维护，重新启用后需重新发现。旧修订不能自动升级。

| 相对路径 | 请求 | 成功响应与前端处理 |
|---|---|---|
| /catalog | section 为 sources 或 resources，可选 query、source_id、kind、offset、limit，默认 0/20，最多 100 | items、total。按 ID 排序。来源行含 source_id、source_revision、kind、title、enabled。资源行含 source_id、resource_id、resource_revision、kind、title。均无连接、凭据及位置 |
| /sources/check | 来源表单 | configuration=COMPLETE、connectivity=NOT_CHECKED。仅检查格式及凭据引用授权，不访问物理库 |
| /sources/save | 来源表单 | 回读新修订。新来源默认启用，编辑不改变启停状态 |
| /sources/read | 来源键 | 来源键、kind、title、host、port、enabled，设置了凭据时须另获权读取 credential_ref |
| /sources/state | 来源键、enabled 布尔值 | 返回新来源修订和 enabled。相同状态或过期修订返回 409 |
| /sources/tables | 来源键、database | items 含 object_name、object_type。仅列当前物理库和获准名单的交集，可能已登记。F 按位置匹配已登记项，缺枚举能力可手工登记 |
| /resources/save | 资源表单 | 返回资源键、kind。仅完成元数据登记，未创建表、上传、解析、索引或发布映射 |
| /resources/read | 资源键 | 资源键、title、kind、enabled、location、origins。enabled 指所属来源。须能读全量血缘才可编辑 |
| /resources/structure | 资源键，可传上次 digest | 返回精确键、kind、digest、observed_at 和获权结构。关系为 STRUCTURE，图为 MANIFEST。无快照时不返回虚构结构 |
| /resources/readiness | 资源键，可传上次 digest | 限关系资源。READINESS 表示按当前授权实时探测通过，包括空表。无业务行、查询授权或 C2 激活含义 |

## 表单和交接

来源表单含 source_id、kind、title 和可选 expected_revision。MYSQL、NEO4J 还须 host、port、credential_ref，DOCUMENT 可省略。凭据引用由 G 选择，禁止提交明文、连接串或实际密钥。表单选择“无”时省略引用，不用占位字符串。

资源表单含来源键、resource_id、title、location、origins 和可选 expected_revision。origins 显式传数组，元素含 resource_id、可选 batch_id，最多 32 项。无血缘传空数组。由 location 字段区分类型，不再接受任意 kind 或可执行语句。以下为表登记示例。

```json
{
  "source_id": "ledger-db", "source_revision": 1,
  "resource_id": "ledger-entries", "title": "会计分录",
  "location": {
    "database": "reporting", "object_name": "entries", "object_type": "TABLE",
    "supply_mode": "REFERENCED", "description": "按账套与分录号定位"
  },
  "origins": []
}
```

| 类型 | location 及发现结果 |
|---|---|
| RELATIONAL | database、object_name、TABLE 或 VIEW 的 object_type、HELD 或 REFERENCED 的 supply_mode，可选 schema、description。MySQL 结构发现要求 schema 省略或与 database 一致。返回可见 columns 的顺序、名称、原生类型、长度精度、可空性和注释，完整可见的 primary_key 与 unique_keys。不给出未授权外表定位 |
| GRAPH | database、subgraph，可选 load_batch_id、supply_mode、description。发现要求当前装载批次和获准清单，nodes 含 label、keys、properties，edges 含 start、relationship、end、properties，方向从 start 到 end。清单不证明图已连通 |
| DOCUMENT | 已获准对象的 storage_key，可选 summary、external_id、document_type、author。不能把浏览器文件名直接当作受控位置。上传、内容版本和解析另行设计 |

F09 跳 F10 时传资源键、kind 和 digest。关系 digest 绑定精确键、原生结构摘要 native_digest 及可见列集合。图 digest 绑定版本、批次及获权节点和边。返回或继续配置时传原 digest 重新检查。A5 仍须从可信端口核验原生结构和实际字段权限。不得使用前端结构正文作为发布依据。未保存资源仅可本地预览。更换来源、资源、版本、批次或权限后清除失效选择。

## 宿主及授权

显式给 build_abc_providers 传 resource_workbench=C1WorkbenchDependencies(...)，再通过 compose_api 装配。默认入口无这些路由。宿主在已确认迁移和授权后启用。

- tenant_for(evidence)、audit(event)、catalog_ids(evidence, section) 来自可信宿主。返回当前租户、用户与调用方权限交集的 ID 列表。G1 每批重新检查 c1.read。审计记录操作、请求号、身份、相关 ID、修订及错误码，不记录正文或凭据。
- relation_reader 使用 MySQLRelationReader(connect)，连接工厂须核验已登记来源、端点、数据库和安全引用的绑定。可选 table_names(evidence, SourceKey, database) 返回最多 1024 个获准名称的 frozenset。可选 columns_for(evidence, ResourceKey) 返回获准列的 frozenset。若不注入列过滤，只有获得整张结构权限才允许 c1.structure.read。
- graph_manifest(evidence, ResourceKey) 返回按当前批次授权的 GraphManifest。缺失枚举或图清单时对应请求返回 503。宿主不得从浏览器接受清单、SQL 或 Cypher。
- 在 c1.metadata 上复用 c1.read、register、update、structure.read，增补 c1.catalog、physical、configure、credential.read、credential.use、enable、disable、tables、bind、graph.manifest、readiness（均带 c1. 前缀）。授权目标详见提供方 _grant。credential.use 绑定实际端点。bind 的位置指纹为严格 location 输出含默认空值，去除 description、document_type、author、summary、external_id 后按键排序、紧凑 ASCII JSON 的 SHA-256，G 应依据可信位置清单匹配。授权失败默认拒绝。

## 失败处理

统一返回 request_id 和 error.code、error.message。400 输入格式错误，401 重新登录，403 无操作或数据权限，404 指定对象不可访问，409 包括 ALREADY_EXISTS、REVISION_CONFLICT、SOURCE_DISABLED、STRUCTURE_CHANGED，422 包括 INVALID_INPUT、INVALID_ASSOCIATION、IMMUTABLE_KIND、CREDENTIAL_REQUIRED。503 包括 C1_SCHEMA_REQUIRED、STRUCTURE_UNAVAILABLE、UNAVAILABLE、COMMIT_UNKNOWN。审计失败且写结果未知时保留输入，回读后再决定下一步。禁止将服务不可用显示为空目录或检查成功。

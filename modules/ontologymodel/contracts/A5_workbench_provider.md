# ABC 工作台 · J08 关系映射与 J10 运行核对

**P4-2 提供方增量**　对照 [V0.14 映射页](../docs/07-optimization/target-design/asset_workbench_v0_14.html#L968)、[联调验收](../docs/07-optimization/target-design/V0.14_前后端接口与联调验收.md)、[BE-05](BE-05_a5_mapping_contract.md)、[BE-10](BE-10_c2_runtime_provider_contract.md)。沿用原有 A5 候选和 C2 配置。此处未修改根协议、Go、Vue 或 G。

## 入口与权限

[ABC 装配](../backend/src/cognitive_platform/abc_provider.py)显式传入 C1 工作台、MappingDependencies、PublicationConfirmations 和可信 HTTP 宿主，才挂载下表接口。目录 ID 按租户和调用者从宿主取得。宿主负责解析确认凭据和装载 C2 导出的候选。未提供 B2 来源读取器和相应 C2 专业端口时，禁止用普通查询冒充获批结果或完整事实。

统一 POST `/api/a5/workbench` 加下表路径。使用 Bearer、application/json、可选 X-Request-ID。无 URL 参数，正文最多 3 MiB，禁止重复键和额外字段。响应 no-store，X-Request-ID 用于追踪。身份、租户、可见列、读范围、审核与激活确认均从可信端取得。前端不能指定数据库连接、用户、原生查询、授权范围或证明正文。

| 操作 | 路径 | 请求与返回 |
|---|---|---|
| 查询目录 | `/catalog` | 可选 query、offset、limit，默认 20，最多 100。返回 total、items，仅含授权关系映射的编号、名称、候选修订、内容摘要和结构摘要 |
| 打开 | `/read` | mapping_id，可选 revision，默认最新候选。返回摘要、candidate 和独立 formal。必须能读当前结构和所用列，无需校验权限 |
| 检查 | `/check` | 下文 Form。返回 valid、mapping_digest、issues，每项用 item_id 和 code 定位。检查不写入 |
| 保存候选 | `/save` | Form。新建省略 expected_revision，编辑传打开时的候选修订。返回 request_id 与新摘要。缺项或静态检查失败不入库 |
| 核对版本 | `/verify` | key、revision、mapping_digest、selections。返回摘要、formal、expected_generation，首次发布为 0。核对当前有效 B1、包字节、C1 双修订及结构 |
| 核对运行 | `/runtime` | 正文就是 key。返回 before 与 current。before 含 current 配置引用或 null、last_revision。current 另给运行状态、原因和映射版本依据 |
| 发布或启用 | `/execute` | intent、consent、selections。返回 request_id 及操作回执。授权和确认方式见下文 |
| 对账 | `/operation` | operation_id。原调用身份回查操作回执，不重新发布或装载 |
| 撤销正式映射 | `/revoke` | mapping_id、expected_generation。返回 request_id 和 REVOKED 的 formal。来源停用后仍可按权限撤销。C2 在后续访问时复核依赖并阻止旧配置读取 |
| 核对获批来源 | `/bindings/check` | metric、selection、requested_slice。返回 selection、source、requested_slice、valid_until。核对 B2 来源和 A5/C1 引用，不创建绑定、不颁发读取许可 |
| 受控预览 | `/query` | config、call_id、query。返回 call_id、config、mapping_revision、has_more、rows。query 仅含 object_item 和可选的 field_item、subject、operation、descending、limit、offset，操作为 LIST 或 COUNT |
| 读取完整事实 | `/facts` | config、call_id、plan_ref、plan_revision、window、dimensions。返回分集合的事实及 evidence_ref。共同观察点、计划、键和覆盖证明由拥有方复核 |
| 读取已审核结果 | `/result` | config、call_id、metric、binding_id、requested_slice。每次只读一个获批度量，返回 value、evidence_ref。缺授权或证明不能降级到明细、重算或普通预览 |

## Form 与原型控件

沿用 [A5 结构](../backend/src/cognitive_platform/domains/a_assets/a5_model.py)和 [请求模型](../backend/src/cognitive_platform/mapping_workbench.py)。Form 包含 mapping_id、candidate、selections 和可选 expected_revision。selections 是资源 ID 到 [C1 结构接口](C1_workbench_provider.md)返回的 digest 的精确字典。每个资源一项。它和候选内容摘要、持久化结构摘要用途不同。

- candidate 需要 name、kind=RELATIONAL、b1、resources、items。b1 固定 domain、model、version、digest。资源用 source_id、source_revision、resource_id、revision，最后一项取 C1 的 resource_revision。同一配置限同一来源修订、同库。说明可用 description、source_note、review_note。
- 各项都有 item_id 与完整 iri。CLASS 选 resource_id、有序 keys 和 template，例如 `urn:ledger:entry/{ledger_id}/{entry_id}`。对象键必须为非空主键或完整唯一键。无法证明的视图、前缀索引不推定唯一。
- DATA_PROPERTY 选 subject 对象项、column、datatype。转换限 IDENTITY 或 INT01_BOOLEAN，可选 equals 二元组。OBJECT_PROPERTY 选 subject、object、via 及有序 subject_columns、object_columns。允许复合键、中间表、自关联和可空外键。目标键、方向和单值约束须有结构依据。静态检查不证明每条业务数据都完整。
- 典型提示包括 UNPROVEN_UNIQUE_KEY、UNPROVEN_FOREIGN_KEY、CARDINALITY_NOT_PROVEN、TYPE_MISMATCH、SPLIT_SOURCE_REQUIRED。切换模型、资源或授权后重新发现结构并核对。页面保留未通过的编辑内容。

## 发布和启用

1. 保存后可以退出，返回时按 mapping_id 回读。key 为 B1 的 asset_id 和 mapping_id。用 /verify 与 /runtime 取得两个独立基线。config 包含 key、revision、digest。
2. Go/G 根据操作生成可信确认。intent 含 action、operation_id（32 位小写十六进制）、key、候选 revision、mapping_digest、expected_generation、原样 before 和带时区 expires_at。consent 是宿主解析的引用。必须与当前身份及完整 intent 一致。新调用明确传 action，旧内部请求省略时保留 PUBLISH_ENABLE 语义。selections 随操作另传并由 ABC 重查。
3. PUBLISH 只发布，ENABLE 使用已发布的准确修订和代次，PUBLISH_ENABLE 依次执行两步。仅启用时不再增加发布代次。C2 装载、验证后签发一次性内部确认，以原指针为前提切换。启用失败时保留已成功的发布，修复后重新核版并另发 ENABLE。
4. 回执含 operation_id、finished、published、status、failure_code、read_error、formal、candidate 和 pointer。status 为 NOT_PUBLISHED、PUBLISHED_NOT_ENABLED、ENABLED 或 STATE_UNKNOWN。仅发布的回执表示该操作未执行启用。仅启用时 published 表示已有正式映射。当前状态始终另读 formal 和 /runtime，核对代次、修订、摘要及 ACTIVE。不能把 HTTP 200、历史回执或目录最新修订显示为当前可取数。
5. 未完成或结果未知时先按原 operation_id 对账，不另发新号。相同确认和请求重试只读回执。保存或撤销结果未知时按映射回读，再核对修订和代次。错误返回 request_id、error.code、error.message，可含 error.issues。400 请求不合规，401/403 身份或范围不足，404 不可见，409 版本或依赖冲突，422 静态不通过，429 缩小查询范围，503 依赖不可用或提交待核实。

## 逐度量和 F/G 分工

metric 固定 B2 的 kind=METRIC、object_id、revision、digest。selection 是 mode（RESULT 或 FACTS）和 binding_id。requested_slice 传 date_role、grain、unit、start、end 及相应 arguments、observed_at。依据 [B2](../backend/src/cognitive_platform/domains/b_cognition/b2_model.py)、[完整事实](../backend/src/cognitive_platform/domains/c_resources/c2_fact_evidence.py)和[结果请求](../backend/src/cognitive_platform/domains/c_resources/c2_model.py)组装。结果行键、批次、物化摘要、贡献范围和实际部署由服务端解析确认。不同度量逐项核对，禁止按同表、同名或同粒度自动复用批准。P5 承接来源编写、审核和合并规则。

F 负责页面、返回上下文和状态提示。Go/G 落实委托双身份、目录与列范围、意图确认、审计和按钮权限。至少区分 a5.catalog/read/validate/create/revise/publish/revoke、C1 结构及物理可见性、A5 派生和 C2 的 read/prepare/provision/validate/activate/query、b2.source.read、c2.fact.read、c2.result.read。应用和用户均需获准实际范围。页面隐藏按钮不能替代服务验权。[P4-3 图映射增量](A5_graph_workbench_provider.md)复用管理接口，增加两条工作台图读取路由。图发布使用 PUBLISH_GRAPH，不传 before。

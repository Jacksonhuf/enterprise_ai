# BE-06 A1/A2/A3 内部契约

适用于同进程调用。依据 CAP-001—003、DEC-004/005/007、产品 V1.1 §5/11、技术架构 V0.3 和 BE06-D01—D14。入口为 `a_assets.a123_service.AssetService`，值类型位于 `a_assets.a123_model`。可信装配提供 A 域 Repository、专业读取 Port、G1 身份和策略提供方及责任主体核验 Port。当前装配范围限于内部调用和测试。

## 对象、责任与分类

| `ProfessionalRef.kind` | 稳定专业键 | `ProfessionalSources.read` 调用 | 保存的有限快照 |
|---|---|---|---|
| `B1_MODEL` | `domain` 和 `object_id` 对应 `Model(domain, model)` | `B1Service.catalog(evidence, (key,))`，要求唯一精确匹配 | 标签、`SEMANTIC_MODEL`、核验时间。逻辑目录未给出确切包版本。 |
| `C1_RESOURCE` | `object_id = resource_id`，`domain` 为空字符串 | `C1Service.get_resource(evidence, resource_id)`，按实际 ID 和主要资源类型核验 | 标题、`RELATIONAL` / `GRAPH` / `DOCUMENT`、资源修订、核验时间。 |
| `A5_MAPPING` | `object_id = mapping_id`，`domain` 为空字符串 | `A5Service.get(evidence, mapping_id)`，沿用 A5 对 B1 和 C1 依赖的受控读校验 | 候选显示名、`RELATIONAL_MAPPING` / `PROPERTY_GRAPH_MAPPING`、Mapping 修订、核验时间。 |

专业键区分大小写。A1 生成 32 位十六进制 UUID，绑定唯一键为 `(module_code, object_type, object_id, domain_key)`。专业修订可随快照更新，绑定保持原逻辑键。快照只投影上表字段。无可用安全显示名时采用专业 ID。结构、定位、正文、Mapping 项、专业操作者和连接信息留在原模块。

A2 管理显示名、简介、业务域、业务认知分类、技术分类和标签。各维度最多 16 个值，排序去重，筛选条件取交集。B1 登记推导其已核实领域和 `B1` 分类，三类对象均推导技术分类。其余业务域和标签经可信装配的有限允许集合提供，业务认知值为 `B1/B2/B3`，技术值见上表。默认允许集合为空，B1 自身领域仍可编辑保留。

A3 的 `Responsibility` 包含必需的 `owner` 和可选的 `maintainer`，均使用 `SubjectRef(kind, subject)`，种类为 `USER` 或 `GROUP`。现有三种公开专业接口没有可信 Owner 字段。新登记明确指定 Owner 后，G1 必须允许分配，并由装配的 `ResponsibilityDirectory.eligible(evidence, subject)` 对精确主体返回 `True`。目录缺失、主体未知或目录故障均拒绝写入。Owner 和维护主体不产生隐式权限。生产目录和身份装配待专项接入。

## 操作与 G1 范围

方法首参数为同一个不透明 `evidence`。A 服务通过可信提供方固定本次 A 调用的身份，调用 BE-02 `AccessControl.authorize`，并原样向专业服务传递证据。委托访问中用户和 Application/Agent 均须获准，范围取两者可访问的交集。专业服务按其契约独立核验；装配方为同一证据使用一致的可信身份来源。

| 方法 | 输入与结果 | G1 动作 |
|---|---|---|
| `prepare_registration` | 专业引用。返回建议的 `Metadata`、已有 ID 或 `None`、缺项 `("owner",)` 或空元组。只读。 | `a1.register`、`a1.read` 和专业读取。 |
| `register_asset` | 专业引用和可选 `responsibility`。已有可读绑定直接返回 `asset_id`。首次登记缺 Owner 返回 `OWNER_REQUIRED`。 | `a1.register`、`a1.read` 和专业读取。新建还须 `a3.assign`。 |
| `find_by_professional_ref` | 精确专业引用。返回绑定 ID 或 `None`。 | `a1.read`。 |
| `get_asset` / `list_assets` | 分别读取单 ID 的 `Asset` 或最多 32 个显式 ID 的资产元组。后者可按引用类别、业务域、业务认知分类、技术类别和标签过滤。 | `a123.read`。所有给定 ID 整体通过后才查询。 |
| `update_metadata` | ID、`Metadata`、`expected_revision`。返回下一 A2 修订。 | `a2.update`。 |
| `update_responsibility` | ID、`Responsibility`、`expected_revision`、原因。返回下一 A3 修订。 | `a3.update`、`a3.assign`。 |
| `responsibility_history` | ID、可选 `after_revision` 和 `limit`（1—100，默认 50）。返回按修订递增的不可变事件元组。 | `a3.history`。 |
| `refresh_professional_snapshot` | ID、A1 `expected_revision`。重新核验专业对象并返回下一 A1 快照修订。 | `a1.refresh` 和专业读取。 |

- 对 `a1.binding`，范围使用 `a1/ref/<module>/<object_type>/<id>`，B1 使用 `a1/ref/B1/MODEL/<domain>/<id>`。`a1.read` 按专业键授权读取绑定身份。登记、预检、唯一冲突后的读回、反查使用同一精确范围。缺该权限时，在读取绑定前拒绝，已有与不存在使用相同拒绝语义。
- 对 `a123.asset`，范围使用 `a1/asset/<asset_id>`。它保护 A 域已记录的身份、有限来源快照和 A2/A3 聚合。专业正文读取和来源刷新仍由专业服务独立判权。快照附核验时间，使用方可判断读到的是哪个时点的来源信息。
- `a3.assign` 的请求包含目标专业键或资产键，以及每个所分配主体的 `a3/subject/<kind>/<encoded-subject>`。主体值按 UTF-8 百分号编码。Actor 记录经核验 User 的 SHA-256 主体摘要及可选客户端种类和摘要，避免记录认证证据和原始操作者标识。A3 责任主体本身另按已授权的责任引用保存和读取。
- 非法引用、专业缺失、不匹配、歧义或无权统一 `AuthorizationDenied`。专业组件故障为 `SOURCE_UNAVAILABLE`，连接或事务故障为 `STORAGE_ERROR`。有权查询的资产不存在时，单项读取和更新返回 `NOT_FOUND`。CAS 或未能读回唯一冲突赢家时返回 `WRITE_CONFLICT`。内部错误使用固定语义，当前未定义 HTTP 映射。

## 事务与后续消费

首次登记在 A 域同一事务插入 A1 身份及唯一绑定、A2 元数据、A3 当前责任及初始历史。专业核验和主体核验先于写事务。竞争唯一键失败的事务回滚后，在新事务按授权专业键读取已提交的赢家。重复登记不执行 A2/A3 更新。

A1 快照、A2、A3 使用独立 CAS 修订。A3 当前值和按修订追加的历史在同一事务提交。刷新只更新 A1 快照字段、核验时间和快照修订，来源读取失败保留最后已核验快照。连接工厂选定 A 域元数据逻辑库，迁移由独立操作显式执行。若提交结果不明，按受控绑定或资产读回核对终态。

BE-07 可引用稳定 `asset_id` 建立 A6 关联，正式生效版本由 A6 管理。BE-08 可按 `ProfessionalRef` 复核真实 B1/C1/A5，按各专业契约取得确切版本。BE-09 可消费授权的 A1/A2/A3 读接口，统一发现和上下文聚合在 A4 实现。

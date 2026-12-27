# B2.1 术语工作台提供方接口 · P3-2

[实施记录](../docs/07-optimization/workbench-v0.14/P3.md) · [输入模型](../backend/src/cognitive_platform/domains/b_cognition/term_drafts.py) · [工作台服务](../backend/src/cognitive_platform/term_workbench.py) · [可执行样例](../backend/tests/contract/test_p32_terms.py)

## P3-2 接口增量

**已确认的交互**　先选必填相关对象，再从该对象、所属属性、关联指标中单选资产名称。禁止自填名称。新建及编辑保存时校验，发布时复核。保存为待生效，成功发布为已生效，原有效版本为已失效。正式定义选填，保存和发布都允许空值。别名继续允许人工录入。

**ABC 已实现，公共网关联调 NOT_RUN**　[宿主装配](../backend/src/cognitive_platform/abc_provider.py)同时注入 B2Dependencies 与 TermWorkbenchDependencies 时挂载。全部为 POST，前缀 `/api/b2/workbench/terms`，JSON 请求，可信 Bearer，响应 no-store。可传 X-Request-ID。保存与发布各需独立 Idempotency-Key，1–128 字符。切换后的写请求只接受下表格式，旧稿能打开，下次保存须补齐。根协议 0.14.0 不变，Go、F/G 分别负责转发、交互、身份与策略。

| 操作 | 请求与结果 |
|---|---|
| 选相关对象 | 复用 [B1 授权候选](B1_workbench_provider.md#p2-3-通用语义引用)，位置 subject，类别 CLASS。返回的完整 target 作为 subject。使用目标所属包的真实域与版本，不由页面拼装 |
| 查资产名称 · `/name-candidates` | 传术语 domain、subject、搜索词及分页。返回有权且已生效的候选，含 display_name、类别、精确 name_source、来源域与版本。先按主体关系和权限过滤，再统计分页。无数据时返回空列表。服务不可用时明确提示，不能开放自由录入 |
| 查重 · `/conflicts` | 以 subject、name_source 替代自由输入的 name。ABC 回读标准名后与别名一起查重。编辑时仅从可信稿或正式基准排除自身，重选对象或名称须重查 |
| 保存 · `/save` | 新建必传 kind、domain、subject、name_source。更新另传稿号和预期工作修订，首次编辑正式版本仍传 base。拒绝空选择、单独提交名称、clear_subject、跨对象伪造或无权引用。按可信来源取 name 形成名称快照，返回稿号、工作修订、缺项、查重状态与授权动作。更新时别名、定义省略保留，空数组或空字符串清空 |
| 回读 · `/read`、`/drafts` | 详情分开返回主体、名称来源、名称快照、版本、定义、别名和 allowed_actions。列表区分术语与同名指标。旧稿缺来源时提示补选，不推断绑定。不可见引用只返回脱敏占位，不能暴露其名称、IRI 或版本。其他历史关系不得被单选框覆盖 |
| 发布 · `/publish` | 传 draft_id、expected_draft_revision 和独立 Idempotency-Key。有冲突时另带与当前稿及所示冲突集合相符的显式确认。成功返回 asset_id、B2 专业修订、摘要、A6 代次、EFFECTIVE 和动作，刷新新旧两版；明确失败保留原有效版和待生效稿。超时或结果未知按原键原体重试 |
| 生效检索 · `/search` | 传 domain 和可选 query、offset、limit。按当前 A6 确认的精确专业版匹配名称、别名，返回 items、total、offset、limit。每项含 base、name、domain、kind、display_status、definition_excerpt、matched_fields、allowed_actions |
| 生效历史 · `/versions` | 传 asset_id 和可选 after_revision（默认 0）、limit。返回 items 和 next_after，按 A6 事件代次翻页，生效过的版本含 base、name、aliases、definition、changed_at、display_status。被替换或停用后历史显示 INACTIVE。未通过发布的候选仍通过工作稿管理 |

`base` 为 asset_id（32 位小写十六进制）、revision（B2 正整数修订）、digest（64 位小写十六进制）、lifecycle_revision（A6 正整数代次）。读取工作稿传 {draft_id}，读取当前生效版直接传 base 的四个字段。首次编辑正式版时嵌套传 base，之后改传 draft_id 和 expected_draft_revision。工作修订、专业修订、生命周期代次分别计数。发布响应同时返回 base 和对应四个字段。回执表示该次操作结果，重试成功后仍需刷新列表。

列表分页 offset 默认 0，limit 默认 20，范围 1–100。query 最多 160 字。/drafts 仅列待生效稿，/search 仅列获权生效版，按名称或别名忽略大小写匹配。definition 最多 2000 字，允许省略或传空串，禁止 null。独立只读字段 source_description 取所选精确版的 B1 注释或指标定义，无说明时为空。禁止前端自动回填到 definition。aliases 最多 32 项，每项去空白后 1–160 字，不得与名称或其他别名重复。

### 名称来源和校验

使用一个判别字段 `name_source.kind` 表达单选来源。身份与显示名分开，名称、搜索词、标签或别名均无权代替身份。

| 类别 | 传输格式 | 后端必须验证 |
|---|---|---|
| OBJECT | `{kind:"OBJECT"}` | 唯一来源即 subject 本身，取该类的业务显示名 |
| PROPERTY | `{kind:"PROPERTY",target:field}` | field 是带包摘要的精确 B1 DATATYPE_PROPERTY。属于所选类或其明确直接父类，复用 B1 归属校验。禁止经其他关系跳转选取无关字段 |
| METRIC | `{kind:"METRIC",asset_id, target:metricRef}` | metricRef 为 B2 的 METRIC 对象 ID、专业修订、摘要及来源。复核 A1 身份、A6 有效版本、读取与引用权限。从术语域的生效指标中，按该版指标对主体的精确类引用或明确统计粒度匹配，无法证明关联时不列入。不能按同域、同名、公式中偶然出现或硬编码清单推断 |

仅上述三类，无规则、推理和行动资产。对象或属性没有可用的业务名称时，技术标识只能帮助辨识，不能直接生成名称。重选对象或版本后清除旧名称来源。上游改名、换版、撤权时提示重新选择，禁止悄悄使用最新版本。选择指标只建立术语引用，不修改指标，不触发取值。B2.1 内的别名不回写 B1 或 B2.2。

示例中 `selectedClass`、`selectedName` 均来自服务端候选，`selectedName.name_source` 原样提交。

```javascript
const input = {
  kind: "B2_TERM", domain: selectedDomainId,
  subject: selectedClass.target, name_source: selectedName.name_source,
  definition: definitionText, aliases: aliasList
}
const saved = await post("/save", input, { "Idempotency-Key": saveKey })
// 保存成功后由用户点击发布。有冲突时必须先展示并由用户明确确认。
if (saved.check_status === "CHECKED" &&
    (!saved.conflicts.length || (saved.confirmation && await confirmMatches(saved.conflicts)))) {
  await post("/publish", {
    draft_id: saved.draft_id, expected_draft_revision: saved.draft_revision,
    ...(saved.conflicts.length ? {confirmation: saved.confirmation} : {})
  }, { "Idempotency-Key": publishKey })
}
```

**权限及失败处理**　F 根据返回动作展示“编辑、保存、发布”。编辑中点击发布由 Go 先保存再发布，待生效详情可直接发布。G 分别核验主体与名称来源的读取和引用、保存、冲突确认、专业审核、发布等权限。ABC 在发布时重新校验来源、标准名、定义、别名、冲突和确切审核证据，再登记或复用 A1 身份，由 A6 生效。无审核证明不得生效。字段问题定位到 subject、name_source、definition 或 aliases.N。未经授权、版本冲突、业务缺项、服务故障应分别处理。后台不得接受浏览器伪造的审批结果、状态或动作。D/E 无新增执行接口。

### 查重与恢复

- 有命中时，保存响应或带 draft_id 且与已保存选择、别名一致的查重响应给出 confirmation。仅在用户确认后原样回传。未保存的预查不能确认，禁止提交布尔值或自行拼装命中列表。ABC 在 B2 查重锁内重算，绑定同一租户稿号、工作修订及命中的对象 ID 与专业修订。409 TERM_CONFLICT 时重新查重、展示并确认，内容变化先保存。无冲突时省略 confirmation。
- 旧稿或旧专业术语没有名称来源时仍可读，提示重新选择，额外历史关系只读保留。不可见或失效目标返回脱敏提示，禁止按同名自动绑定。待生效列表保留有权打开的稿号并返回 name=null、name_source_redacted=true，不按隐藏名称匹配，重新选择后才可发布。历史 P3-1 的 name、clear_subject 写法已停用。

- 每个命中项包含 object_id、revision、name、domain、reason、matched。SAME_NAME 表示同域同名，CROSS_DOMAIN_NAME 表示跨域同名，ALIAS 表示同域别名交叉命中。跨域仅别名相同可并存。指标不进入术语查重。纯工作稿不预占名称。
- 只有 CHECKED 且 conflicts 为空，才可提示“当前可见术语中未发现重复”。保存后 DENIED 表示无查重权限，UNAVAILABLE 表示本次未完成查重，STALE 表示重放时稿件已更新。此时仍按成功保存处理。查重是提示，不能代替发布时的锁内复核和授权确认。
- G1 复用 draft.create/read/save/revise/formal.read/reference。查重需要 b2.check_conflicts，未建稿时使用 b2/list/term，已建稿或已有术语使用 b2/term/{object_id}，均附 b2/domain/{domain}。候选逐个校验 B2 读取权限。相关对象另核 B1 精确版本、A1、A6 及审核证明。
- 错误结构沿用 `{request_id,error:{code,message,issues?}}`。400 校验错误按 path 定位（如 aliases.1），401 登录失效，403 无权，404 稿不可见，409 稿修订、正式基准或幂等冲突，422 引用不可用或缺少可信审核，503 服务不可用或结果未知。保存结果未知时用原键原体重试，禁止新键盲目重复建稿。

### 审核与宿主

- 受信宿主提供 `TermWorkbenchDependencies(connect, tenant_for, owner_display, audit, grant_for=...)`。前四项为稿库连接、可信租户、显示名和审计端。B2 侧注入 `B2Dependencies(connect, reviews)`。专业存储沿用 B2 版本表和查重锁，稿件与操作沿用 P1 两表。
- G 分别核验 draft.publish、b2.create/edit、b2.check_conflicts、必要的 b2.confirm_conflicts、b2.review、A1 登记和 a6.activate。查询另需获权的 b2.list/read、draft.formal.read、a6.read/history 等。审核与冲突确认独立，允许同一有权人员触发。审计记录稿号、工作修订、确认摘要及成功的专业版本标识。
- 已有精确审核由 reviews.read_approval 回读。首次审核由可信 grant_for(evidence, reference) 提供 ReviewGrant，复用 [ReviewAuthority](../backend/src/cognitive_platform/domains/b_cognition/b2_reviews.py) 校验授权与时效，commit 必须原子地仅写首次决定，latest 无记录返回 None。已有拒绝、撤销或过期记录不得重新当作首次批准。ABC 不接受页面传入证明。缺证明或缺签发能力时阻止生效，[本机 MySQL 审核与撤销](../docs/07-optimization/workbench-v0.14/P3-mysql.md)已验证，预发布身份策略和审计仍待 G 联调。
- 名称及说明只来自已授权来源。B2 术语自身定义为空时摘要为空，不对上游描述建副本。A4 保留已有非空定义的检索和上下文用途。工作稿标识及选名内部元数据不进入 A4 正文。

**ABC 宿主装配**　[审核适配器](../backend/src/cognitive_platform/domains/b_cognition/term_reviews.py)实现首次签发、回读与撤销。把同一实例传入 B2Dependencies，使发布、A6 校验和正式检索共同使用最新审核。以下变量由可信宿主提供，非术语仍委托原审核读取者。

```python
from cognitive_platform.abc_provider import B2Dependencies, TermWorkbenchDependencies
from cognitive_platform.domains.a_assets.be11_professional import B2Approval
from cognitive_platform.domains.b_cognition.term_reviews import MySQLTermReviews

reviews = MySQLTermReviews(
    b2_connect, identity_provider=identity, policy_provider=policy,
    authorized=verify_historical_grant, approval=B2Approval, other_reviews=existing_reviews,
)
b2 = B2Dependencies(b2_connect, reviews, metric_source_reader=metric_source_reader)
term_workbench = TermWorkbenchDependencies(
    b2_connect, tenant_for, owner_display, audit, grant_for=issue_grant,
)
```

- 向 build_abc_providers 传入 b2 和 term_workbench，并使用相同身份与策略提供方。issue_grant(evidence, reference) 从可信上下文取得审核人、应用、范围和时效。reviewer 为用户 subject 按 UTF-8 计算的 SHA-256 小写十六进制值。verify_historical_grant(evidence, grant, decision) 须核对原审核授权、应用、范围及撤销状态，普通读者无须是原审核人。
- G 单独核验 b2.withdraw_review，资源 b2.definition，范围包含 b2/term/{object_id}、该版本的 /version/{revision} 以及 b2/domain/{domain}。后台通过 reviews.withdraw(evidence, reference) 撤销精确版本，复核审核时不再返回有效证明。A6 停用另行授权。撤销和失效均不得退回旧的 A6 事件推定批准。
- [预发布宿主](../backend/src/cognitive_platform/weknora_preprod_host.py#L719)当前读取 A6 事件，尚未装配术语工作台。启用 TERM 前必须将读取方切换到本适配器，并完成独立批准、撤销、跨用户检索与审计验证。不得在生产宿主复用测试身份或授权策略。

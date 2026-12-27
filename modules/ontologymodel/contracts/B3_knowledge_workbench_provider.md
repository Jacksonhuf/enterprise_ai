# B3 四类知识编制接口 · P7-1

[实施及验证](../docs/07-optimization/workbench-v0.14/P7.md) · [BE-13 正式上下文](BE-13_b3_2_and_context_contract.md) · [入参模型](../backend/src/cognitive_platform/domains/b_cognition/knowledge_drafts.py) · [HTTP 挂载](../backend/src/cognitive_platform/workbench_rest.py)

## 接入

ABC 宿主使用 `build_abc_providers(..., model_workbench=..., b2=..., b3=..., knowledge_workbench=True)`，通过 `compose_api` 显式挂载。model_workbench 提供 B 工作稿连接、租户解析、责任人显示和审计。B3 使用自己的专业账号。原 B3.2 及旧版审核读取端口继续注入。旧五项 0.14.0、P1 的 0.14.1 和根契约不变。新版 B3.1 编制投影只走本组接口，旧 P1 的简单稿可在新版按原稿号打开并保存升级。

所有操作为 POST，前缀 `/api/b3/workbench/knowledge`。要求 UTF-8 JSON、Bearer 以及可信宿主解析的用户和应用双身份。提交 save、publish 时要求 Idempotency-Key，允许 X-Request-ID。未提供的可选项省略。禁止提交身份、审核结果、允许动作或执行结论。

| 路径 | 输入 | 输出与使用 |
|---|---|---|
| /drafts | kind、domain，可加 query、offset、limit | 可读待生效稿、当前修订、动作及 can_create |
| /search | 同 drafts | 当前已生效资产及 base，按正式版本名称匹配 |
| /reference-candidates | kind、position、selection | selection 沿用 B1 Candidates，取 position=reference，选确切包后从对象下钻属性与关系。用 target、field 或 step.relation 的精确引用 |
| /dependencies | kind、domain、position、source，可分页及检索 | source 选 METRIC、RULE 或 B3。B3 另传 category，可选已有 B32_METHOD。返回 name、target |
| /check | kind、name、domain、content、references | issues 为待补或阻断项。positions 为可用位置。anchors 以 0 起始定位段落和片段。review_points 提醒审核人关注业务含义 |
| /save | 检查表单加下述编辑定位 | 返回 draft_id、draft_revision、display_status、allowed_actions、issues、request_id。最小新稿只需 kind、name、domain |
| /read | 仅 draft_id 或平铺完整 base | 受权表单、状态、动作及校验。旧专业快照无法无损还原时只读，返回 professional 与 readonly_reason=NO_EDIT_PROJECTION |
| /publish | kind、draft_id、expected_draft_revision | 单次请求分别验权、审核、登记并生效。成功返回 base、object_id、draft_id、request_id、EFFECTIVE |
| /versions | asset_id，可加 after_revision、limit | A6 正式版本历史、状态和 next_after。换版后原生效版显示 INACTIVE |

base 包含 asset_id、revision、digest、lifecycle_revision。新建不带定位，续存传 draft_id 与 expected_draft_revision。从当前正式版编辑传 base，提交完整表单。编辑产生待生效稿，原版本持续有效直到新版本发布成功。历史版本只读。检查与保存使用相同内容，调用检查时去掉编辑定位及 removed_ref_ids。

## 四类正文与引用

每类都含 limitations、sources，加上下列字段共 27 个位置。每位置正式要求 1 至 12 段，按数组顺序保存。每段编译后最多 2000 字符。definition 独立必填，summary 省略或空白时以 definition 摘录，aliases 最多 12 项。正式定义沿用 96 KiB 限制。

| kind | 其余位置 | 审核要点 |
|---|---|---|
| B31_EXPERIENCE | background、insights、applicability | 趋势需要连续观测，经验只供参考 |
| B33_JUDGMENT | questions、scenarios、evidence_basis、reasoning、conclusions | 分清事实、推断、结论和待证项 |
| B34_DECISION | questions、scenarios、factors、evaluation、principles | 必需准入条件在先，未证实的候选不获许可 |
| B35_ACTION | situations、objectives、recommendations、constraints、implementation、risks | 责任岗位独立于资产责任人，不自动发起写入 |

以下是可保存的部分经验稿示例。正式发布前需补全定义及其余位置，并换成当前有权使用的精确引用。

```json
{
  "kind": "B31_EXPERIENCE",
  "name": "费用异常复核经验",
  "domain": "finance",
  "content": {
    "sections": {
      "insights": [{"segments":[{"text":"按同一期间复核"},{"ref_id":"limit1"},{"text":"。"}]}],
      "sources": [{"segments":[{"text":"季度复核记录"}]}]
    }
  },
  "references": [{
    "ref_id":"limit1", "position":"insights", "purpose":"核对预算口径",
    "necessity":"OPTIONAL", "mode":"EXACT", "usage":"KNOWLEDGE",
    "target":{"source":"B2","kind":"METRIC","object_id":"available","revision":1,
              "digest":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
  }]
}
```

- 每个行内引用有独立 ref_id，正文和引用清单须一一对应。整项依赖用 position=asset，无行内片段。最多 32 项。跨段重复使用同一目标时分配不同 ref_id。文字中不得伪造 ⟦引用⟧。后台用这些标记保留正式段落中的位置，工作台以 segments 和 references 为准。
- background 开放 B1 对象、属性、关系和指标。按 HTML 四类正文选择器，scenarios、situations、objectives、questions、limitations、constraints、applicability 再开放规则。其他专业正文还可选 B3。sources 只选关联知识或手写出处。B3.2 视角、步骤按 exact 版本和 local 定位，不传前序运行结果。
- 引用采用显式选择 EXPLICIT、精确模式 EXACT。necessity 默认 REQUIRED，可选 OPTIONAL 或 CONDITIONAL。条件项需 condition，条件局部目标另需 basis，含确切规则、inputs、evidence。作用域与必要性分开保留。整体必需项不能用同号局部参考覆盖。
- usage 默认 KNOWLEDGE。如依赖正式确定性结果，B2 指标或规则显式选 DETERMINISTIC。发布需受信端口 `knowledge_support(evidence, target)` 明确认可精确目标，否则 BINDING_REQUIRED。此检查不产生执行结果。D 单能力执行及跨步骤证据见 P7-3。
- 遮蔽时只返回 ref_id、position、redacted=true。按原稿修订及原位置保存，禁止修改目标、移植、伪造或带遮蔽发布。确认移除时同步删除正文节点和清单条目，save 另交 removed_ref_ids。旧依赖不得静默丢失。

## 状态、权限与恢复

同租户有效登录人可读写已有工作稿，创建资格单独判断。发布验 draft.publish、b3.create 或 b3.edit、b3.review、登记与生命周期权限。引用同时检查 draft.reference、专业对象、精确生效版本和访问范围。用户与应用分别验权。允许同一授权人点击一次完成审核发布，审核记录由后端生成。审核失败不切换原指针。前端将 revise 显示为「编辑」。

沿用工作台 request_id 与 error.code、message，必要时附 issues。401/403 处理身份与权限，404 不可见，409 处理并发修订、同键异体或版本变化，422 处理缺项、引用、专业审核和能力缺失，503 COMMIT_UNKNOWN 保留原键与原请求重试。收到成功回执后重新查当前状态。历史重放的回执不能覆盖后续换版或停用。

# ISSUE-017 · F/G 业务证据抽屉未展示 business_evidence.basis.limits

| 项 | 内容 |
|---|---|
| 收件人 | **F/G 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-16 |
| 类型 | 缺陷 |
| 严重度 | 中：数值结果正确，但业务限制未进入权威证据面板 |
| 状态 | 已修复并最终回归（2026-12-16 修复 `ff17981`；2026-12-17 最终 MVP 回归 `04225b2`） |

## 1. 现象

同一执行的 BFF evidence API 已返回结构化的
`business_evidence.basis.limits`：

```json
{
  "business_evidence": {
    "basis": {
      "limits": [
        "未纳入替代料、后续到货和采购取整",
        "原始缺口不等于下单数量，也不构成交期承诺",
        "此处仅展示本次处理记录，不代表已完成独立审计。"
      ]
    }
  }
}
```

但在 F/G 对话页“依据与来源”抽屉中，文本只出现
`calculation_basis.limitations` 的最后一条
“此处仅展示本次处理记录，不代表已完成独立审计。”，前两条业务限制未展示。
UI 检查 `ui-350-limits` 和 `ui-400-limits` 在同一执行、同一响应下均失败。

## 2. 复现

1. 用 demo-user 打开“补货缺口验收 449”，提问
   “SO1002 需求增加到 350 后，有多少物料缺口？”。
2. 打开回答的“查看依据与来源”。
3. 对比 BFF `GET /api/v1/cognitive/evidence/<execution_id>?session_id=...&message_id=...`
   的 `business_evidence.basis.limits` 与抽屉文本。

证据：

- `docs/development/artifacts/e2e-20261215/out/evidence_350.json`
- `docs/development/artifacts/e2e-20261215/ui/so1002-350-drawer.txt`
- `docs/development/artifacts/e2e-20261215/ui/so1002-350-evidence.png`
- `docs/development/artifacts/e2e-20261215/out/chat_350.json`

## 3. 影响

- 用户只能看到“有 4 项原始缺口”和数值，但看不到“未纳入替代料、后续到货、
  采购取整”“原始缺口不等于下单数量”等直接影响解读的业务边界。
- 业务限制由 D/E 结构化产出，页面却只渲染了其中一条技术性说明，形成
  “权威面板少展示、模型回答自由补充”的不一致。
- 资产、服务、版本和结果表均可能只在 Evidence API 中完整，用户在页面上
  缺少同口径的限制说明。

## 4. 期望

1. 证据抽屉从同一 `business_evidence.basis` 渲染业务口径与限制，并标明
   来源/数据时点；不要再从 `calculation_basis.limitations` 单独取子集。
2. 若 D/E 继续同时返回 `calculation_basis.limitations`，明确两者关系，
   避免页面上出现两套不同的限制来源。
3. 增加 350/400 的 UI 回归，断言 `business_evidence.basis.limits` 的每条
   业务限制在证据抽屉可见，且与同次 evidence 响应一致。

## 5. 责任划分

| 方 | 责任 |
|---|---|
| F/G | 证据抽屉渲染同一 `business_evidence` 结构；UI 回归 |
| D/E | 确认 `basis.limits` 与 `calculation_basis.limitations` 的权威边界和兼容策略 |

## 修复记录（2026-12-16）

- 修复：`evidencePresentation` 从 `business_evidence.basis.limits` 读取业务
  限制，并与 `calculation_basis.limitations` 去重合并；证据抽屉按业务限制
  在前、技术性说明兜底的顺序展示同一份限制列表。
- 回归：`evidencePresentation.test.ts` 新增三条业务限制及去重用例；浏览器
  打开已有 350 会话证据抽屉，“未纳入替代料”“原始缺口不等于下单数量”
  和“本次处理记录”三条限制均可见，且不显示资产 ID；截图
  `docs/development/artifacts/e2e-20261215/ui/evidence-basis-limits.png`。
  `vue-tsc --noEmit` 与前端单元测试通过。
- 证据：`docs/development/artifacts/e2e-20261215/out/fix_verify.json`。

## 最终 MVP 端到端回归（2026-12-17）

- 最终报告：[`docs/development/test-report-mvp-e2e-20261217.html`](../development/test-report-mvp-e2e-20261217.html)；
  原始证据：`docs/development/artifacts/mvp-final-20261217/out/evidence_mvpfinal.json`。
- 最终执行 `exe_62c972bee2ab4f888bdc3200a426c7bd` 的证据抽屉仍展示三条
  `business_evidence.basis.limits`，并同步展示上下文范围与处理过程；
  owner 证据读取 200，跨用户/未绑定/未知消息均为 404。
- 状态：关闭；最终报告第 8.1 节保留 UI 实拍。

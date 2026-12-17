# ISSUE-018 · 启用 A4 Context Bundle 后模型回答可能暴露内部字段

| 项 | 内容 |
|---|---|
| 收件人 | **F/G 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-16 |
| 类型 | 缺陷 |
| 严重度 | 中高：面向用户的回答出现内部 ID 和内部 Bundle 状态，违反业务证据边界 |
| 状态 | 已修复并最终回归（2026-12-16 修复 `ff17981`；2026-12-17 最终 MVP 回归 `04225b2`） |

## 1. 现象

在测试应用 `app_fc02ffb7323afb8284a6d236`
（暴露 `cognitive_get_asset_context` 和 `cognitive_call_service`）的
一次真实模型执行中，A4 `/api/a4/context-bundle` 返回
`completeness=LIMITED`、`limits=LOCAL_STRUCTURE`、`truncated=true`。
模型回答直接写入用户可见文本：

```text
asset_id 7877fb757aed4d6dadbe9abf149e5329（Replenishment integration，version 1.1.1，activation_revision 1），
completeness = LIMITED，limits = LOCAL_STRUCTURE，truncated = true，warnings = LOCAL_STRUCTURE；
...
execution_id：svc_88b1311403f04d2f9c79a96b
```

同一应用、同一提示词的另一次浏览器运行没有输出这些字段，说明这是
LLM 自由文本的不确定性，而不是稳定的业务展示。

对照：测试应用回答 JSON 为
`docs/development/artifacts/e2e-20261215/out/chat_bundle350b.json`；
浏览器运行回答为
`docs/development/artifacts/e2e-20261215/ui/e2e-bundle-350-answer.txt`。

## 2. 复现

1. 使用测试应用（或任何暴露 `cognitive_get_asset_context` 的发布应用）。
2. 提问 “SO1002 需求增加到 350 后，有多少物料缺口？请先读取资产上下文再计算。”
3. 检查回答文本是否包含 `asset_id`、`completeness`、`limits`、`truncated`、
   `warnings`、`svc_` 等内部字段。

A4 bundle 直读证据：
`docs/development/artifacts/e2e-20261215/out/a4_bundle_probe.json`
（`completeness=LIMITED`、`limits=["LOCAL_STRUCTURE"]`、`truncated=true`）。

## 3. 影响

- 业务用户看到内部资产 ID、内部字段名和执行标识，违反
  `docs/architecture/execution-evidence-contract.md` 的“用户看到的只有业务
  语义，不暴露内部资产 ID/实现细节”的边界。
- 同一问题两次回答格式不同，业务限制可能被写成内部枚举值
  （如 `LOCAL_STRUCTURE`），用户难以理解“哪些资料缺失、影响什么”。
- 证据抽屉本身做了业务化展示，模型回答与证据抽屉的展示边界不一致。

## 4. 期望

1. F/G 的模型运行层不要将 A4 Bundle 的内部 ID、completeness/limits/warnings
   枚举直接当作面向用户字段。应把“完整性、缺失内容、限制”转换为业务语言，
   并保留内部值仅在证据/审计层。
2. 若需要让模型遵循 Bundle 限制，应在 system/tool 层给出业务化的输出约束，
   并在回答落库前做一次结构化检查；禁止把内部 asset_id/service_execution_id
   放进用户可见文本。
3. 引入固定模型/回放或断言回归，覆盖“回答不包含内部资产 ID 和内部枚举名”，
   同时保留业务限制语义。

## 5. 责任划分

| 方 | 责任 |
|---|---|
| F/G | 模型回答生成与输出边界、提示/守卫、UI 展示 |
| A/B/C + D/E | 提供面向业务解释的 completeness/limits 描述，不改变内部证据字段 |

## 修复记录（2026-12-16）

- 修复：系统提示词不再要求模型保留或输出 `exact`、`completeness`、`limits`、
  `warnings`、`missing_content_families` 等内部字段，明确内部资产 ID、服务 ID
  只能用于工具参数；新增 `UserFacingAnswer` 输出守卫，在 `Engine.Run` 和
  `ContinueRun` 返回前移除内部 ID、字段名与原始枚举，并将完整性、缺失内容、
  `B2/B3/C1` 等转换为业务语言。B2 指标链路同步移除资产 ID 与 `B2` 标签。
- 回归：`answer_guard_test.go` 覆盖泄漏样本、业务限制保留与正常文本不变；
  `chat_b2_metric_test` 断言指标回答不含资产 ID/B2；真实测试应用执行
  `exe_0a05163765644cb090397c7d6f27b337` 的回答未出现任何内部字段，
  并保留“资产上下文只覆盖了模型结构的一部分”等业务限制。Go 测试通过。
- 证据：`docs/development/artifacts/e2e-20261215/out/fix_verify.json`。

## 最终 MVP 端到端回归（2026-12-17）

- 最终报告：[`docs/development/test-report-mvp-e2e-20261217.html`](../development/test-report-mvp-e2e-20261217.html)；
  原始证据：`docs/development/artifacts/mvp-final-20261217/`。
- 最终执行 `exe_62c972bee2ab4f888bdc3200a426c7bd` 的模型回答与 UI 均未出现
  内部资产 ID、服务执行 ID 或原始枚举字段；UI 通过结构化
  `context_summaries` 显示业务化上下文范围。旧输出守卫保留。
- 状态：关闭；最终报告步骤 3/4/11 记录完整链路。

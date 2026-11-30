# R18 应用分类范围占位（2026-11-30）

## 设计依据与边界

Figma UI V1.1 节点 `4-2` 的应用门户在名称/用途搜索旁展示“全部分类”。当前 F/G
应用目录没有 A 域分类权威提供的分类枚举，也没有可用于筛选的公开接口。

本批只处理应用门户的可见范围提示，不建立平行分类、不提交固定 Mock 分类、不改变
应用查询参数，也不把“全部分类”伪装为可操作筛选。分类值、分类层级和接口所有权仍
由 A 域确认。

## 实现

- 应用使用视图显示“全部分类”选择控件，和名称/用途搜索处于同一工具栏。
- 控件显式禁用，值为“全部分类”；可访问名称说明“分类筛选待接入资产分类权威”。
- `title` 明确分类筛选尚待 A 域权威接入，用户不会被引导到无效交互。
- 管理视图不显示该控件，避免把业务使用范围提示混入管理操作。
- 桌面工具栏最大宽度从 620px 调整为 780px；640px 以下分类控件独占一行。
- 增加3个静态 UI 状态锚点，防止分类范围、禁用状态类名和职责说明静默丢失。

## 验证

```text
npm run test:cognara          159/159 PASS
vue-tsc --noEmit              PASS
npm run build                 3459 modules PASS
check:cognara-bundle          266790/266790/809253 bytes PASS
UI state contract             9 views + App shell, 124 anchors PASS
```

使用已构建前端、最小本地 HTTP 夹具和真实 Chromium 在 1280×720 与 390×844 下验证：

- “全部分类”可见且输入处于 disabled/readonly；
- 组合控件具有明确可访问名称和职责提示；
- 390px 视口无横向溢出。

截图：

- [桌面 1280px](artifacts/r18-application-category-scope-1280.png)
- [窄屏 390px](artifacts/r18-application-category-scope-390.png)

## 验收边界

本轮是本地前端专项和 Chromium 夹具回归，不包含真实 A 域分类接口、真实身份、
A/B/C、MySQL、Figma API 同步、人工像素签收或生产 UAT。R18/R02 整项保持开发中，
分类筛选在 A 域提供冻结分类契约前不开放。

# R18 服务契约真实 Tab 面板专项报告

日期：2026-11-29（Asia/Shanghai）

## 目标

服务契约 Drawer 的输入/输出 Tabs 仍在 Tabs 外部渲染契约表。本轮将契约内容接入真实
面板，并完成当前 F/G `AccessibleTabs` 的真实面板收口。

## 实现

- References 的契约 Tabs 传入 `panel-id="service-contract-panel"`。
- ServiceContract 和契约调用说明统一包裹在该容器内。
- 活动 Tab 的 `aria-controls`/`aria-labelledby` 指向真实契约内容。
- A11Y 静态门禁新增要求：所有 `accessible-tabs` 必须声明 `panel-id`。
- Browser smoke 增加输入/输出 tabpanel 必须直接包含 `.service-contract`。

## 验证

通过：

- 134 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3464 modules transformed。
- Bundle：startup/largest JS 258902 bytes，total JS 798726 bytes。
- 64 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- `tabpanel "输入契约"` 内 `.service-contract` 数量为 1。
- `tabpanel "输出契约"` 内 `.service-contract` 数量为 1。
- 真实面板 ID 为 `service-contract-panel`。

当前已接入真实面板的页面：

- 应用列表；
- 应用详情；
- 应用编辑器；
- 治理身份/运营；
- 服务契约 Drawer。

## 限制

- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。
- 真实面板是同一容器承载活动 Tab 内容；复杂并行面板保持策略仍按各页面实际结构设计。

## 结论

当前 F/G 已知 `AccessibleTabs` 已全部从空壳面板升级为真实内容关联，并由静态门禁防止
新增空面板回归。R18 整体逐页像素和人工签收继续保持开发中。

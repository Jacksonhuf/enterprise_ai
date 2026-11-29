# R18 应用编辑器真实 Tab 面板专项报告

日期：2026-11-29（Asia/Shanghai）

## 目标

应用编辑器四组配置位于同一表单容器中，但此前该容器在 Tabs 外部，选中的 `tabpanel`
仍是空语义壳。本轮将真实表单容器接入活动 Tab。

## 实现

- 编辑器传入 `panel-id="editor-config-panel"`。
- 现有 `.form-panel` 容器增加同一 ID，四组配置继续共用同一受控区域。
- `AccessibleTabs` 把活动 Tab 的 `aria-controls`/`aria-labelledby` 指向该真实容器。
- TDesign 内部空面板保持 `presentation` 并从可访问树隐藏。
- Browser smoke 增加基础信息和模型组必须在对应 tabpanel 内找到实际字段。

## 验证

通过：

- 134 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3464 modules transformed。
- Bundle：startup/largest JS 258902 bytes，total JS 798456 bytes。
- 64 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- `tabpanel "基本信息"` 内 `应用名称` textbox 数量为 1。
- `tabpanel "模型与提示词"` 内 `提示词` textbox 数量为 1。
- AX 树显示 `tabpanel "模型与提示词"` 直接包含主模型、提示词及其说明，不再为空壳。

## 限制

- 治理与契约 Tabs 仍待接入真实 `panel-id`。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

应用编辑器 Tab 与真实配置表单已建立完整可访问关联。R18 整体逐页签收继续保持开发中。

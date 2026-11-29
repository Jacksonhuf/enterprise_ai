# R18 设置表单字段可访问名称专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

真实浏览器探索发现，TDesign Form 的视觉标签没有自动成为内部 input/textarea 的可访问
名称。设置页只能通过 CSS 或 placeholder 定位字段：

- 按 `textbox[name="时区"]` 找不到输入框；
- 语言/密度选择框的名称落在外层 `div`，真实 input 没有名称。

## 实现

- Settings 页面读取每个 `.t-form__item` 的可见标签。
- 去除必填星号后，将标签写入实际 `input` / `textarea` 的 `aria-label`。
- 使用 mounted/updated 语义增强，自动覆盖当前及后续设置字段。
- Browser smoke 从 CSS 定位改为按可访问名称定位。
- A11Y 静态门禁要求 Settings 保留该标签增强逻辑。

## 验证

通过：

- 133 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3463 modules transformed。
- Bundle：startup/largest JS 258462 bytes，total JS 797489 bytes。
- 63 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- `textbox[name="语言"]`：1 个。
- `textbox[name="时区"]`：1 个。
- `textbox[name="界面密度"]`：1 个。
- `textbox[name="显示名称"]`：1 个。
- 修改显示名称并点击“重新加载”后：
  - 出现 `重新加载未保存设置？` Dialog；
  - 初始焦点在关闭控件；
  - 确认后表单恢复服务器值，Dialog 从 DOM 移除。

## 限制

- 当前增强作用于设置页表单；编辑器、治理新建授权等复杂表单仍需逐项使用可访问名称定位
  进行后续审计。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

设置页实际表单控件已与视觉标签建立可访问名称关联，CSS 定位不再作为语义测试依据。
R18 整体逐页像素和人工签收继续保持开发中。

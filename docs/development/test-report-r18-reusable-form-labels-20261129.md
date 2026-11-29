# R18 通用表单可访问名称专项报告

日期：2026-11-29（Asia/Shanghai）

## 范围

将设置页已验证的表单标签能力抽成通用工具，覆盖：

- 标准页面内 TDesign Form；
- Teleport 到 body 的 TDesign Dialog；
- Teleport 到 body 的 TDesign Drawer。

## 实现

- 新增 `formLabels`：
  - 从 `.t-form__item` 读取可见 label；
  - 去除必填星号并规范空白；
  - 只在父项恰好有一个原生 control 时写入；
  - 已存在 aria-label/aria-labelledby 时保留原值；
  - 避免把组级标签错误覆盖到多个 checkbox/radio control。
- `AccessibleDialog`、`AccessibleDrawer` 在语义增强阶段自动调用该工具。
- Settings 与 Editor 页面根节点在 mounted/updated 后应用相同工具。
- A11Y 静态门禁要求两个标准页面及两个浮层包装器保留该能力。
- Browser smoke 改为按可访问名称定位编辑器与创建应用抽屉字段。

## 验证

通过：

- 134 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3464 modules transformed。
- Bundle：startup/largest JS 258902 bytes，total JS 797826 bytes。
- 64 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 设置页：语言、时区、界面密度、显示名称均可按可访问名称定位。
- 应用编辑器基础组：`应用名称`、`业务描述` 均唯一可定位。
- 模型组：`主模型`、`提示词` 均唯一可定位。
- Teleport 创建应用 Drawer：`应用名称`、`业务描述` 均唯一可定位。

## 限制

- 多 checkbox/radio 组不会把整组标签强行写到每个选项上，选项自身标签继续作为名称来源。
- 自定义非原生复选控件的完整标签关系仍需逐项验收。
- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境。

## 结论

表单标签增强已成为可复用能力，并覆盖标准页面和 Teleport 浮层。R18 整体逐页像素和
人工签收继续保持开发中。

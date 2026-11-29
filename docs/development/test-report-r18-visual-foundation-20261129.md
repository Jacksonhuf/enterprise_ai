# R18 跨页面视觉基础专项（2026-11-29）

## 目标

前序页面已分别完成 Figma 方向优化，本轮统一全局视觉基础，减少卡片、状态、表格、
焦点和空态在不同页面之间的漂移。本轮不改变业务逻辑。

## 统一内容

- 定义表面、边框、主次文字、品牌色、卡片/面板圆角、卡片/浮层阴影和焦点环变量。
- 统一页面最小宽度、背景、文本渲染和选区颜色。
- 标题增加统一行高和字距。
- 链接、按钮、输入框和可聚焦元素增加统一 `focus-visible`。
- 禁用按钮统一 not-allowed 光标。
- 面板、资源卡、状态卡和发布卡统一边界、圆角、阴影和 hover。
- 状态徽标统一最小高度、圆角、字重，并补齐 success/warning/danger/info。
- 表格统一表头字号/字重、边界、阴影、行 hover 和最后一行边界。
- 增加全局 reduced-motion 降级。

## 防漂移门禁

新增 `frontend/scripts-check-design-tokens.mjs`，静态检查 16 个视觉基础锚点，并接入
`test:cognara`。缺少令牌、状态色、焦点规则或 reduced-motion 时 CI 失败。

## 验证

| 检查 | 结果 |
|---|---|
| `node frontend/scripts-check-design-tokens.mjs` | 通过，16 项 |
| 前端入口 import closure | 通过，51 个文件 |
| R18 manifest 身份门禁 | 通过，41 个抽页 |
| `package.json` 设计令牌门禁接线 | 通过 |

## 未验证

- 当前无 `frontend/node_modules`，不能执行 Vite build、Vue 类型检查及浏览器回归。
- 当前无 Go 工具链和运行二进制，不能重新生成全站 R18 截图。
- 颜色对比、字体渲染、像素差异和键盘焦点顺序仍需真实浏览器与设计签收。

## 结论

跨页面视觉基础已统一并加入静态门禁；R18 仍保持开发中。

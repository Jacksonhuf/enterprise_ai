# R18 Tab Class 作用域与应用页视觉专项（2026-11-29）

## 设计依据

Figma UI V1.1：

- `4-2` 应用页：使用内容区主宽度搜索框、窄幅视图 Tab、应用卡片和底部使用说明。
- `34-3404` 应用配置：四组配置使用页级 Tab，Tab 与表单之间保留稳定间距。

原型仍是只读设计输入，不自动同步代码。

## 发现的问题

1. 应用搜索输入被共享组件固定为 260px，未使用应用页可提供的 620px 内容宽度。
2. 应用卡片图标和“标准应用”标识纵向堆叠，卡片顶部层级松散。
3. `AccessibleTabs` 使用 `inheritAttrs: false` 并把调用方 `class` 直接传给
   TDesign 内层；Vue scoped CSS 无法命中内层节点，导致应用页 Tab 的
   `max-width: 360px` 失效并铺成近整行白底。
4. 同样问题使编辑器 `.config-tabs` 和治理 `.governance-tabs` 的页级
   `margin-top` 不稳定依赖内层样式。

## 实现

- `ResourceSearchInput` 增加显式 `wide` 模式，应用页使用 100% 可用宽度；
  其他上游工具栏保持默认 260px。
- 应用卡片增加横向 heading 区，图标与“标准应用”标识同排。
- `AccessibleTabs` 将 class/style 绑定到真实外层 host，其他属性继续透传给
  TDesign Tabs。
- 保留所有既有 Tab ARIA、键盘、真实 `panel-id` 和懒加载语义。
- 视觉门禁增加 wide search 与 Tab class 作用域锚点；UI 状态门禁增加应用搜索/卡片结构。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，140 tests / 0 failed |
| 前端入口闭包 | 通过，66 文件 |
| 视觉基础 | 通过，34 anchors |
| A11Y | 通过，20 个入口闭包文件 |
| UI 状态 | 通过，9 views + App shell / 54 anchors |
| 键盘 | 通过，19 个入口闭包 Vue 文件 |
| Cognara `vue-tsc` | 通过 |
| Vite 生产构建 | 通过，3466 modules |
| Bundle | startup/largest JS 260328 bytes；total JS 800423 bytes |

真实 Chromium + 本地 Go 服务验证：

- 应用页视图 Tab host 为 `360×48`，不再铺满整行。
- 搜索框使用 620px 页面内容宽度，卡片 heading 高 40px，行列关系正常。
- “最近使用”为唯一选中 Tab，`aria-controls=application-view-panel`；
  对应真实容器具有 `role=tabpanel`。
- 编辑器 `.config-tabs` 计算样式 `margin-top: 20px`，切到模型组后
  `editor-config-panel` 仍为真实 `tabpanel`。
- 治理 `.governance-tabs` 计算样式 `margin-top: 20px`，运行状态为唯一活动 Tab。
- 浏览器 error 日志为空。

## 边界

分类筛选仍等待正式数据归属，未增加伪造分类。R18 全量逐页像素与人工产品签收仍未完成。

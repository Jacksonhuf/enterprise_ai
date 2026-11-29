# R18 AccessibleTabs 应用层包装专项（2026-11-29）

## 背景

TDesign 1.19.2 Tabs 的导航项和面板都是普通 div，没有标准 tablist/tab/tabpanel 语义，
也不能使用方向键导航。应用层根属性无法修复内部节点，因此新增受控包装组件。

## 实现

- 新增 `AccessibleTabs.vue`，内部仍使用原 TDesign Tabs。
- MutationObserver 在子节点或 class 变化后补语义，避免破坏原组件状态。
- 自动生成稳定 tab/tabpanel ID。
- 导航容器补：
  - `role="tablist"`；
  - `aria-label`；
  - `aria-orientation="horizontal"`。
- 导航项补：
  - `role="tab"`；
  - `aria-selected`；
  - `aria-controls`；
  - `aria-disabled`；
  - roving `tabindex`。
- 面板补：
  - `role="tabpanel"`；
  - `aria-labelledby`；
  - `tabindex=0`。
- 键盘支持 ArrowLeft/Right/Up/Down、Home、End、Enter、Space；跳过禁用项。
- 四处 Tabs 已替换：应用详情、编辑器、治理页两处、服务契约。
- 浏览器 smoke 检查 tablist/tab/panel 关系，并执行 ArrowRight 移动、Enter 激活。

## 验证

| 检查 | 结果 |
|---|---|
| 焦点环绕、禁用跳过、Home/End 纯逻辑 | 通过 |
| AccessibleTabs 及 4 页面脚本语法 | 通过 |
| A11Y 契约（含 Tabs 语义） | 通过，19 文件 |
| 键盘契约 | 通过，18 Vue 文件 |
| UI 状态契约 | 通过，9 页面 / 43 锚点 |
| 动作反馈契约 | 通过，21 锚点 |
| 前端入口闭包 | 通过，55 文件 |
| R18 manifest 身份门禁 | 通过，41 抽页 |

## 未验证

- 当前无 `node_modules`、Go 和运行二进制，实际 Chromium Arrow/Enter 回归未执行。
- MutationObserver 对真实 TDesign DOM 的顺序映射仍需浏览器验证。
- TDesign 升级后可能改变 class/DOM，必须重新执行门禁和浏览器回归。

## 结论

F/G 已补应用层 Tabs 可访问语义和键盘路径；上游组件未修改，R18 仍待真实浏览器签收。

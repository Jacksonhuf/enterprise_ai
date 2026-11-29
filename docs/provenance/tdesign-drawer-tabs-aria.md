# TDesign Drawer / Tabs 1.19.2 ARIA 源码核对

核对日期：2026-11-29。

固定版本：`tdesign-vue-next@1.19.2`

固定提交：`ce4c6e99181eba087bad3ce006e9dc5f6faf6caf`

## Drawer

官方源码：
https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/drawer/drawer.tsx

源码事实：

- 根 Drawer div 设置了 `tabindex=0`。
- 根节点自身没有 `role="dialog"` 或 `aria-modal`。
- 组件 `inheritAttrs:false`，但将 `context.attrs` 展开放到根 div，因此应用层标签可透传。
- Drawer 原生监听 Escape，并依据 `closeOnEscKeydown` 和 popup 栈关闭。
- 默认关闭控件是带点击事件的 `div`，本身没有按钮角色。

F/G 处理：

- 所有 8 个应用 Drawer 显式设置 `role="dialog"`、`aria-modal="true"` 和
  `aria-label`。
- 所有 Drawer 显式声明 Esc 策略。
- 浏览器 smoke 打开服务契约 Drawer 后验证 Escape 隐藏。
- 默认关闭 div 的问题暂由页面级 Esc 路径兜底，仍需上游修复或后续应用层替代。

## Tabs

官方源码：

- https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/tabs/tabs.tsx
- https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/tabs/tab-nav-item.tsx
- https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/tabs/tab-panel.tsx

源码事实：

- Tabs 外层为普通 div。
- Tab 导航项为普通 div，主要依赖 click，没有 `role="tab"`、`tabindex` 或方向键逻辑。
- Tab 内容为普通 div，没有 `role="tabpanel"` 或与导航项的 ARIA 关联。

F/G 处理：

- 新增 `AccessibleTabs.vue` 应用层包装，保留 TDesign 原渲染和事件。
- 运行时补齐 `tablist / tab / tabpanel`、`aria-selected / controls / labelledby` 和
  roving `tabindex`。
- 增加 Arrow 方向键、Home/End、Enter/Space 键盘路径。
- 四处 TDesign Tabs 使用已切换为包装组件，禁止直接导入 `Tabs as TTabs`。
- browser smoke 已加入浏览器 ARIA 关系和方向键/Enter 激活断言。

上游 TDesign 1.19.2 本身仍未修复 Tabs 语义；后续升级时需要重新检查并可能移除包装。

## 升级要求

升级 TDesign 后重新核对 Drawer attrs 透传、Esc 行为和 Tabs DOM 语义。若上游增加默认
ARIA，移除重复的应用层属性并更新门禁。

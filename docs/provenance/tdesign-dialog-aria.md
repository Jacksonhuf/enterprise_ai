# TDesign Dialog 1.19.2 ARIA 与焦点源码核对

核对日期：2026-11-29。

固定版本：`tdesign-vue-next@1.19.2`

固定提交：`ce4c6e99181eba087bad3ce006e9dc5f6faf6caf`

官方来源：

- Dialog：https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/dialog/dialog.tsx
- DialogCard：https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/dialog/dialog-card.tsx

## 源码事实

- Dialog 打开时主动 blur 当前焦点，没有设置初始焦点。
- DialogCard 根节点没有 `role="dialog"` 或 `aria-modal`。
- Dialog 没有内建 Tab 焦点循环。
- Dialog 没有关闭后恢复原焦点的逻辑。
- Dialog attrs 透传到 Teleport 外层上下文，而不是 DialogCard 本身。

F/G 处理：

- 新增 `AccessibleDialog.vue`，固定 attach 到包装器内部唯一容器，避免 Teleport 逃逸。
- 对 DialogCard 补 `role="dialog"`、`aria-modal`、标题 ID 和 `aria-labelledby`。
- 打开后聚焦首个可操作控件，没有控件时聚焦 DialogCard。
- Tab/Shift+Tab 在 Dialog 内循环。
- 关闭后恢复打开前焦点。
- 四处应用 Dialog 已切换到包装组件。

## 升级要求

升级 TDesign 时必须重新核对 DialogCard DOM、Teleport、ARIA 和焦点行为。若上游已提供
完整能力，移除重复包装并更新门禁。

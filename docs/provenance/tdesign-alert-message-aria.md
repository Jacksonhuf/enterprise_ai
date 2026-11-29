# TDesign Alert / Message 1.19.2 ARIA 源码核对

核对日期：2026-11-29。

固定版本：`tdesign-vue-next@1.19.2`

固定提交：`ce4c6e99181eba087bad3ce006e9dc5f6faf6caf`

官方来源：

- Alert：https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/alert/alert.tsx
- Message：https://github.com/Tencent/tdesign-vue-next/blob/ce4c6e99181eba087bad3ce006e9dc5f6faf6caf/packages/components/message/message.tsx

## 核对结论

当版 Alert 根节点仅设置组件 class 和可见性 class，没有 `role`、`aria-live` 或
`aria-atomic`。

当版 Message 根节点同样仅设置主题/可关闭 class 和动画节点，没有内置 live-region
语义。

因此：

- TAlert 与 Message 不能替代动态读屏播报。
- F/G 的全局 polite/assertive live region 是必要能力，不是重复播报源。
- 对手动播报页面，错误 TAlert 明确设置 `aria-live="off"`，视觉内容仍可普通浏览。
- 成功 Message toast 同步调用 polite announcement；错误使用 assertive。

## 升级要求

升级 `tdesign-vue-next` 时必须重新核对这两个组件的根节点 ARIA。若上游增加默认
`role=alert` 或 live-region，必须同时调整 F/G 播报去重策略，避免双重播报。

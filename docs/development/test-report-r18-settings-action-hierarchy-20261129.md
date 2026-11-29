# R18 设置页操作层级专项（2026-11-29）

## 问题

设置页“重新加载”和“保存”使用相同默认高强调样式，保存仅在失焦时显示差异；
窄屏下也没有独立操作组布局。

## 实现

- 编辑操作增加 `role=group` 和“设置操作”可访问名称。
- “重新加载”改为 outline 次要操作。
- “保存”保留唯一 primary 强调。
- 640px 以下操作组占满内容宽度，按钮等宽换行。
- UI 状态门禁增加 `settings-actions` 锚点。

没有修改设置草稿版本、CAS、冲突处理、未保存确认或偏好刷新逻辑。

## 验证

| 检查 | 结果 |
| --- | --- |
| `npm run test:cognara` | 通过，144 tests / 0 failed |
| UI 状态 | 通过，9 views + App shell / 67 anchors |
| Cognara `vue-tsc` | 通过 |
| Vite 生产构建 | 通过，3467 modules |
| Bundle | startup/largest JS 260619 bytes；total JS 802250 bytes |

真实 Chromium + 本地 Go 服务：

- 1280px 下“重新加载”为描边按钮，“保存”为唯一主按钮。
- 600×900 下操作组宽 508px，两个按钮各约 250px。
- 操作组键盘语义为“设置操作”。
- 浏览器 error 日志为空。

## 边界

本轮只调整设置操作层级和响应式布局，不改变配置权威、保存版本或权限。

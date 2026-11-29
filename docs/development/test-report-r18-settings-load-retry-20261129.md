# R18 设置加载失败恢复专项（2026-11-29）

## 问题

设置页只读分区首次加载失败时只显示错误，没有页面内重试入口；可编辑分区重试成功后，
之前的 assertive 错误播报文本仍残留在 live region 中。

## 实现

- 抽取统一 `loadPage`，同时覆盖可编辑配置、模型目录和其他只读配置。
- 仅在初始加载失败且当前没有未保存输入时显示“重试加载”。
- 可编辑草稿存在未保存修改时，继续使用未保存确认流程，支持取消重载。
- 成功恢复后先清理旧 polite/assertive 播报，再播报“设置已加载”。
- UI 状态门禁增加 `canRetryLoad`、重试按钮和成功播报锚点。

## 验证

| 检查 | 结果 |
| --- | --- |
| `npm run test:cognara` | 通过，145 tests / 0 failed |
| UI 状态 | 通过，9 views + App shell / 70 anchors |
| Cognara `vue-tsc` | 通过 |
| Vite 生产构建 | 通过，3467 modules |
| Bundle | startup/largest JS 260628 bytes；total JS 802991 bytes |

真实 Chromium：

- 后端运行时完成登录，再停止本地 Go 服务。
- 通过 SPA 账户菜单进入通用偏好，页面显示“无法编辑”和“重试加载”。
- 重启本地 Go 服务后点击重试，表单恢复、状态变为“已同步”。
- live region 只保留“设置已加载”，旧 assertive 错误文本已清除。
- 测试未保存设置；浏览器 error 日志为空。

## 边界

重试只重新读取当前设置分区，不重放失败保存、不绕过版本冲突，也不自动提交本地修改。

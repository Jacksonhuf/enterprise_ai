# R18 TDesign Alert/Message ARIA 审计专项（2026-11-29）

## 上游源码结论

固定 `tdesign-vue-next@1.19.2`，提交
`ce4c6e99181eba087bad3ce006e9dc5f6faf6caf`：

- Alert 根节点没有 `role`、`aria-live`、`aria-atomic`；
- Message 根节点没有内建 live-region 语义；
- 因此视觉 Alert 和 toast 不能替代屏幕阅读器动态播报。

完整来源记录见
[tdesign-alert-message-aria.md](../provenance/tdesign-alert-message-aria.md)。

## 页面接入

- 应用详情：详情/历史/恢复错误 assertive；恢复草稿成功 polite。
- 应用列表：错误 assertive；进入应用 loading/成功路径 polite。
- 聊天：初始加载、回答、证据、停止接收、错误和复制反馈。
- 编辑器：错误/冲突 assertive；保存、发布和不确定提交结果反馈。
- 治理：加载/授权/异常错误 assertive；授权和异常成功 polite。
- 登录：验证中 polite、失败 assertive。
- 资产/服务目录：目录错误 assertive。
- 设置：偏好/配置/模型错误 assertive；保存和模型测试成功 polite。

## 去重策略

手动播报页面仍设置错误 TAlert `aria-live="off"`，但上游 Alert 本身没有 live 语义，
该属性主要用于未来升级时保持单一动态播报源。Message toast 同步调用 polite/assertive，
因为当前 Message 没有内建播报。

## 验证

| 检查 | 结果 |
|---|---|
| 播报去重/覆盖策略 | 通过 |
| 6 个修改页面 TypeScript 脚本语法 | 通过 |
| 动作反馈契约 | 通过，21 锚点 |
| UI 状态契约 | 通过，9 页面 / 43 锚点 |
| 可访问性契约 | 通过，18 文件 |
| 键盘契约 | 通过，17 Vue 文件 |
| 前端入口闭包 | 通过，53 文件 |
| R18 manifest 身份门禁 | 通过，41 抽页 |

## 未验证

- 当前无真实浏览器和读屏，ARIA 最终 DOM、重复播报和播报时机未验收。
- 当前无 `node_modules`、Go 工具链和运行二进制，无法执行真实 SSE/错误/重试矩阵。
- TDesign 升级后必须重新核对上游源码和本策略。

## 结论

TDesign 当版缺少内建 live-region 的问题已确认并由应用层补齐；R18 完整读屏验收仍开放。

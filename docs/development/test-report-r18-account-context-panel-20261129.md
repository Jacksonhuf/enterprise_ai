# R18 账户与企业上下文面板专项（2026-11-29）

## 设计依据

Figma 企业认知平台 UI V1.1，节点 `35-3354 账户与租户切换`。设计要求账户面板
展示当前账户、当前企业、组织切换规则和账户设置，并明确切换组织时需重新处理上下文。

当前身份接口没有返回可切换组织列表，也没有 R10 的租户切换与上下文隔离契约，
因此本轮不伪造组织选项，不把静态“演示企业”做成可切换控件。

## 实现

修改：

- `frontend/src/cognara/App.vue`
- `frontend/src/cognara/theme.css`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

改动：

- 账户弹层宽度从 276px 调整为 332px，并在低高度视口限制最大高度和内部滚动；
- 当前企业区域增加管理员可见的“管理企业”入口，目标为 `/settings/tenant`；
- 增加“企业上下文隔离”说明：会话、证据与偏好按当前企业读取，切换需由身份源重新授权；
- 保留当前账户、角色、语言偏好、个人资料、通用偏好和退出操作；
- 非管理员不显示企业管理入口；
- Tab 正反向焦点循环、Escape 关闭和触发按钮焦点恢复保持可用。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| UI 状态契约 | 通过，9 views + App shell，81 anchors |
| Cognara TypeScript | 通过 |
| `vite build` | 通过，3454 modules |
| bundle | 通过；startup/largest 261622 bytes，total JS 794178 bytes |
| `scripts-smoke.mjs` 语法 | 通过 |
| 目标文件 `git diff --check` | 通过 |

真实 Chromium，Windows Chrome，管理员身份，本机 Go 验证服务：

| 检查 | 结果 |
|---|---|
| 1280×720 面板 | 宽 332px、高 531px；`scrollHeight=clientHeight=529`，当前内容完整可见 |
| “管理企业” | 指向 `/settings/tenant`，点击后到达“企业设置”，账户弹层关闭 |
| Tab 正向/反向 | 关闭按钮反向循环到“退出当前账户”，再正向回到关闭按钮 |
| Escape | 账户弹层卸载、触发按钮 `aria-expanded=false` 并获得焦点 |
| 390×844 面板 | 宽 332px、左右不越出视口；页面宽度 375px，小于 390px 视口 |
| 浏览器控制台 | error 为空 |

截图：

- [1280×720 管理员账户上下文](D:/congnara/enterprise_ai/docs/development/artifacts/r18-account-context-admin-1280.png)
- [390×844 管理员账户上下文](D:/congnara/enterprise_ai/docs/development/artifacts/r18-account-context-admin-390.png)

## 边界

- 未展示或模拟不存在的“可切换组织”；
- 未把“管理企业”当作租户切换；
- 真实组织列表、目标租户、撤销和缓存清理仍依赖 R10；
- R18 全页面逐帧视觉与最终人工签收仍未完成。

## 结论

账户面板已补齐当前企业、隔离规则、管理员入口和响应式滚动，
同时保持 R10 未接入时不做虚假切换的边界。R18 保持开发中。

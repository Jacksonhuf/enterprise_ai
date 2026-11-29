# R18 账户弹层焦点与语言偏好专项报告

日期：2026-11-29（Asia/Shanghai）

## 范围

对照 Figma UI V1.1 节点 `35-3354`，继续完善账户与当前企业弹层。本轮只使用现有
principal 与 `settings/general` 数据，不伪造企业列表或租户切换；真实企业切换继续
依赖 R10 身份源。

## 实现

- 账户弹层保留 `role=dialog`、可访问名称和 Escape 关闭，并增加显式 Tab 焦点循环。
- 焦点顺序覆盖关闭按钮、语言调整、个人资料、通用偏好和退出账户；正向与反向到达
  边界时均在弹层内循环，不逃逸到页面后方。
- Esc 关闭后焦点恢复到“账户菜单”触发按钮。
- 详情展示当前企业、当前角色和语言偏好；“调整”链接进入现有 `/settings/general`。
- 账户状态新增 `language`，从已认证的 `settings/general` 快照读取 `zh-CN` / `en-US`；
  注销时恢复默认 `zh-CN`。页面明确标注为“语言偏好”，不冒充已切换整套界面语言。

主要文件：

- `frontend/src/cognara/App.vue`
- `frontend/src/cognara/theme.css`
- `frontend/src/cognara/stores/auth.ts`
- `frontend/src/cognara/displayPreferences.test.ts`
- `frontend/scripts-check-accessibility.mjs`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-check-keyboard-contract.mjs`
- `frontend/scripts-smoke.mjs`

## 验证

通过：

- 124 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3457 modules transformed。
- Bundle：startup/largest JS 256684 bytes，total JS 789600 bytes。
- 58 文件入口闭包、23 视觉锚点、20 文件 A11Y、9 页面 + App shell 共 49 状态锚点、
  19 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 交互通过：

1. 以验证业务用户登录。
2. 打开账户菜单，确认当前企业、角色和“简体中文”语言偏好可见。
3. 初始焦点位于关闭按钮；`Shift+Tab` 后焦点到退出账户，形成反向循环。
4. 从退出账户按 `Tab` 回到关闭按钮，形成正向循环。
5. 按 `Escape` 后弹层隐藏，焦点恢复到“账户菜单”按钮。

## 限制

- 企业切换尚未实现。当前后端只返回单一 principal tenant，没有可切换企业列表、租户
  目标或切换后上下文隔离 API；不能以静态 UI 冒充 R10 能力。
- 语言目前仅作为已保存偏好显示，未声明整套界面已经完成国际化运行切换。
- 官方 `scripts-smoke.mjs` 仍缺本地平台二进制和完整依赖环境；本轮真实浏览器交互由
  已运行验证服务覆盖，不能替代完整 41 页 R18 像素签收。

## 结论

账户弹层焦点闭环和语言偏好展示已实现并验证。R18 保持开发中；下一共享壳层工作应在
R10 提供真实企业列表与切换契约后再接入企业切换，避免前端保存第二套租户权威。

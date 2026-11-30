# R18 账户组织切换范围与面板层级修复（2026-11-30）

## 设计依据与边界

Figma UI V1.1 节点 `35-3354` 的账户抽屉包含组织切换规则、“切换组织”和“取消”。
真实组织目录、目标租户和切换后的撤销/上下文清理仍依赖 R09/R10 身份契约。

本批不伪造可切换组织，不读取或缓存第二套租户状态，也不改变登录/退出和当前企业
数据。界面只明确说明切换尚未接入，并提供可实际关闭账户面板的“取消”操作。

## 实现

- 当前企业下方增加“切换组织”范围说明，明确组织目录、目标租户和撤销契约待接入。
- “切换组织”按钮保持 disabled，并通过 title 标注 R09/R10 依赖。
- 增加“取消”按钮，关闭面板并把焦点恢复到账户菜单触发器。
- 禁用按钮不进入键盘焦点循环，原有关闭、Tab 环绕和 Escape 行为保持不变。
- 修复共享壳层实际视觉缺陷：sticky 侧栏未建立高于页面内容的根层叠上下文，导致账户
  面板打开时应用 Tab 和空态文字覆盖到面板上。侧栏建立 `z-index: 40` 层叠上下文，
  并增加静态门禁防止回退。

## 验证

```text
npm run test:cognara          159/159 PASS
vue-tsc --noEmit              PASS
npm run build                 3459 modules PASS
check:cognara-bundle          267268/267268/809731 bytes PASS
UI state contract             9 views + App shell, 128 anchors PASS
```

使用已构建前端、最小本地 HTTP 夹具和真实 Chromium 验证：

- 账户面板包含明确禁用的“切换组织”和可用“取消”；
- 取消后面板卸载，焦点返回账户菜单；
- 桌面与 390px 下账户面板均位于页面内容之上；
- 390px 视口无横向溢出。

证据：

- [账户面板 1280px](artifacts/r18-account-switch-scope-1280.png)
- [账户面板 390px](artifacts/r18-account-switch-scope-390.png)

## 验收边界

本轮是本地前端专项、最小 HTTP 夹具和本地 Chromium 回归。没有真实 SSO、组织目录、
租户切换、A/B/C、MySQL、Figma API 同步、人工像素签收或生产 UAT。R09/R10/R18/R22
均不因本轮关闭。

# R02 跨路由键盘焦点矩阵（2026-11-30）

## 目标

为 R02 的 `KEYBOARD_A11Y_FULL` 增加真实浏览器自动证据。矩阵不替代人工读屏，但必须
证明登录、应用、构建、编辑器、治理、个人偏好和拒绝页的键盘焦点能进入可见、可命名、
有可见指示的内容控件，并且不存在隐藏焦点。

## 实现

- 在真实 F/G Chromium 门禁中增加7条路由的 Tab 序列；
- 登录和拒绝页探测2次，其余页面最多8次；
- 正常到达文档边界时记录实际步数并结束，不把离开页面误判为焦点陷阱；
- 每一步检查元素非 body、可见、非 aria-hidden、具有可访问名称和焦点指示；
- TDesign 控件同时检查内部 input 与最近焦点宿主的 outline/box-shadow；
- 登录身份选择器原生 input 的可访问名称由占位符“请选择”修正为“选择验证身份”；
- 输出机器可读焦点报告，并增加静态门禁防止该名称回退。

## 覆盖

```text
/login
/apps（demo-user）
/build/apps（demo-engineer）
/build/apps/channel-replenishment/edit（demo-engineer）
/governance/access?tab=grants（demo-admin）
/settings/general（demo-user）
/governance/access（demo-user，拒绝态）
```

实际结果：7条路由、37个焦点，全部满足可见、有名称、有焦点指示。机器报告见
[r02-keyboard-focus-matrix-20261130.json](fixtures/r02-keyboard-focus-matrix-20261130.json)。

## 回归

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit                     PASS
npm run build                        3459 modules PASS
真实 F/G + Chromium 全门禁            PASS
7-route keyboard focus matrix        PASS
```

## 边界与未关闭项

本轮没有执行 NVDA/JAWS/VoiceOver 等真实读屏人工验收，也没有覆盖所有弹层、画布、
拖拽和第三方 ProseMirror/SVG 内部快捷键。`KEYBOARD_A11Y_FULL` 仍保留为全局 open
gap；Figma 人工签收、真实身份导航和生产 UAT 仍开放，R02 不关闭。

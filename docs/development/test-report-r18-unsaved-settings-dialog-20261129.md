# R18 设置页未保存修改确认专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

设置页仍通过 `window.confirm` 处理：

- 有未保存修改时离开当前设置分区；
- 有未保存修改时重新加载。

原生确认框与应用视觉、焦点管理和播报体系割裂，也无法使用统一 Dialog 的键盘循环。

## 实现

- 新增 `UnsavedChangesPrompt` 管理异步决策，确保同一时刻只有一个待确认操作。
- 设置页改用 `AccessibleDialog`：
  - 离开提示；
  - 重新加载提示；
  - “继续编辑”取消当前动作；
  - “离开 / 重新加载”才解决原路由或重载 Promise。
- Vue Router 离开/更新守卫返回异步结果，Dialog 选择完成前不继续导航。
- 保留浏览器 `beforeunload` 作为硬刷新/关闭窗口的安全兜底。
- A11Y 静态门禁禁止 Settings 再使用 `window.confirm`。

## 验证

通过：

- 133 项前端与 TDesign 生命周期测试全部通过，其中新增 2 项未保存确认测试。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3463 modules transformed。
- Bundle：startup/largest JS 258462 bytes，total JS 797045 bytes。
- 63 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 50 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证：

- 在通用偏好修改时区后点击“个人资料”：
  - 出现 `离开未保存设置？` Dialog；
  - 初始焦点在可访问关闭按钮。
- 点击“继续编辑”：
  - URL 仍为 `/settings/general`；
  - 输入仍为 `Europe/London`；
  - Dialog 从 DOM 移除。
- 再次点击“个人资料”并选择“离开”：
  - 路由继续到 `/settings/profile`。

## 限制

- 硬刷新和关闭浏览器标签仍使用浏览器安全提供的原生提示，页面无法定制该浏览器级提示。
- 完整 browser smoke 仍需本地平台二进制和依赖环境；本轮通过真实运行页面验证了离开确认主路径。

## 结论

设置页不再使用不一致的 `window.confirm`；站内未保存导航已切换到可访问、可测试的统一
Dialog 流程。R18 整体逐页像素和人工签收继续保持开发中。

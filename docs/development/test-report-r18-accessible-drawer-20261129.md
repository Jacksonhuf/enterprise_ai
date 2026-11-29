# R18 Drawer 打开态焦点生命周期专项报告

日期：2026-11-29（Asia/Shanghai）

## 背景

核对 TDesign 1.19.2 源码确认：

- Drawer 只给根节点 `tabindex=0`，打开时不会聚焦首个控件。
- 关闭控件是普通 `div`，没有 button 角色、键盘激活和可访问名称。
- 没有 Tab/Shift+Tab 焦点循环。
- 关闭后由组件自身再次聚焦 Drawer 根节点，可能覆盖业务页面恢复的触发器焦点。

## 实现

新增 `AccessibleDrawer.vue`，保留 TDesign Drawer 原 Body Teleport、遮罩、尺寸和动画：

- 打开时记录触发元素，聚焦可访问关闭按钮或首个可见控件。
- 关闭按钮补 `role=button`、可访问名称、`tabindex=0` 和 Enter/Space 激活。
- 在文档捕获阶段处理 Tab/Shift+Tab，焦点在 Drawer 首尾循环。
- 关闭后延迟到下一动画帧恢复原触发器，避免被 TDesign 的 Drawer 根节点聚焦覆盖。
- 无关闭按钮属性时默认启用关闭按钮；调用方显式禁用时仍遵循原设置。
- 内部 TDrawer 仍仅在可见时挂载，延续关闭态不进入可访问树的保证。

已接入 8 个 Drawer：

- 应用创建
- 聊天证据
- 应用发布差异
- 资产/服务详情
- 编辑器资产/服务选择
- 发布检查
- 治理对象详情
- 新增资源授权

## 验证

通过：

- 125 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3459 modules transformed。
- Bundle：startup/largest JS 256883 bytes，total JS 793082 bytes。
- 59 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 49 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 交互：

- 打开“引用详情”后，初始焦点为 `关闭引用详情` button；Tab 循环保持在该 Drawer 内；
  Esc 后焦点恢复到“查看详情”触发按钮。
- 打开“创建认知应用”后，初始焦点为 `关闭创建认知应用` button。
- `Shift+Tab` 从关闭按钮移动到“取消”，`Tab` 从“取消”回到关闭按钮。
- Esc 关闭后焦点恢复到“新建应用”按钮。
- 关闭后页面不再保留对应 `role=dialog` 节点。

## 限制

- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境；本轮使用真实运行页面
  验证键盘焦点、可访问名称和关闭态 DOM。
- Drawer 内部若出现时间较晚才挂载的动态控件，已在 MutationObserver 存在期间持续补充
  语义，但复杂第三方嵌入控件仍需逐项验收。

## 结论

F/G 当前 8 个 Drawer 已由统一包装器提供初始焦点、键盘关闭、焦点循环和关闭恢复；
R18 完成本轮共享浮层生命周期闭环，整体逐页像素与人工签收仍保持开发中。

# R18 Dialog 关闭控件与真实生命周期专项报告

日期：2026-11-29（Asia/Shanghai）

## 背景

继续核对 TDesign 1.19.2 Dialog 源码与真实 DOM，确认：

- 默认关闭控件是普通 `span`，只有 click 处理器，没有 button 角色、键盘激活或可访问名称。
- Dialog 打开时主动 blur 当前焦点，包装器若打开后再读取 `document.activeElement`，会丢失
  原触发按钮。
- 包装器用 `v-if` 立即销毁 Dialog 会打断 TDesign 300ms 关闭过渡，关闭后的焦点恢复可能
  被浏览器重置为 body。

## 实现

`AccessibleDialog.vue` 本轮补齐：

- Dialog 关闭态监听 `focusin`，记录最近一次外部焦点并在触发元素上写入本地返回标记。
- Dialog 关闭控件补 `role=button`、`关闭+标题` 可访问名称、`tabindex=0` 和 Enter/Space。
- Tab/Shift+Tab 保持 Dialog 内首尾循环。
- TDialog 改用 `lazy + destroy-on-close`，由 TDesign 自身管理关闭动画和卸载。
- 监听真实 `closed` 生命周期后恢复原触发焦点，不再与过渡相互覆盖。
- 支持触发元素重渲染时通过本地 return marker 找回；关闭后不再保留 `role=dialog`。

## 验证

通过：

- 125 项前端与 TDesign 生命周期测试全部通过。
- Cognara `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3459 modules transformed。
- Bundle：startup/largest JS 258083 bytes，total JS 794362 bytes。
- 59 文件入口闭包、23 视觉锚点、21 文件 A11Y、9 页面 + App shell 共 49 状态锚点、
  20 Vue 键盘文件、21 动作反馈和播报去重门禁通过。

真实 Chromium 验证“重命名对话”：

- 打开后初始焦点为 `关闭重命名对话` button。
- `Shift+Tab` 从关闭按钮移动到“保存”。
- `Tab` 从“保存”回到关闭按钮。
- Enter 激活关闭按钮可关闭 Dialog。
- TDesign 关闭过渡完成后，焦点恢复到原“重命名：新对话”触发按钮。
- 关闭完成后 `role=dialog` 数量为 0。

## 限制

- 官方完整 browser smoke 仍依赖本地平台二进制和完整依赖环境；本轮通过真实运行页面
  验证 DOM、ARIA、键盘和关闭生命周期。
- 命名 slot 转发仍是后续扩展项；当前四个 Dialog 均使用默认 slot。

## 结论

统一 Dialog 已具备可访问关闭控件、初始焦点、Tab 循环、键盘关闭、真实过渡生命周期和
关闭焦点恢复。R18 整体逐页像素和人工签收继续保持开发中。

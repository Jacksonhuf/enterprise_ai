# R18 Drawer/Tabs ARIA 结构专项（2026-11-29）

## 上游事实

固定 `tdesign-vue-next@1.19.2` 提交 `ce4c6e99`：

- Drawer 根节点有 `tabindex=0` 和 Escape 逻辑，但没有内建 dialog 角色。
- Drawer 通过 `context.attrs` 将应用属性透传到根节点。
- Tabs 外层、导航项和面板均为普通 div；导航项以 click 为主，没有完整
  tab/tablist/tabpanel、tabindex 或方向键语义。

来源见
[tdesign-drawer-tabs-aria.md](../provenance/tdesign-drawer-tabs-aria.md)。

## 本轮实现

- 8 个应用 Drawer 全部显式增加：
  - `role="dialog"`；
  - `aria-modal="true"`；
  - 动态或静态 `aria-label`；
  - 显式 Esc 策略。
- A11Y 静态门禁逐 Drawer 检查以上属性。
- 现有 browser smoke 已覆盖 Drawer Escape 隐藏。
- Keyboard 门禁继续要求 Drawer/Dialog 的 Esc 策略。

## Tabs 开放项

Tabs 不能通过简单根属性补齐完整语义。需要后续选择：

1. 实现应用层 AccessibleTabs 包装组件；
2. 对固定 TDesign 版本做经过测试的 DOM/Vite 补丁；
3. 等待上游修复后升级并移除补丁。

在未完成前，不宣称所有 Tab 已支持方向键和标准 tablist/tabpanel 关联。

## 验证

| 检查 | 结果 |
|---|---|
| 6 个包含 Drawer 的页面脚本语法 | 通过 |
| A11Y Drawer 契约 | 通过，18 文件扫描 |
| Keyboard Drawer/Dialog Esc 契约 | 通过，17 Vue 文件 |
| UI 状态契约 | 通过，9 页面 / 43 锚点 |
| 动作反馈契约 | 通过，21 锚点 |
| 前端入口闭包 | 通过，53 文件 |
| R18 manifest 身份门禁 | 通过，41 抽页 |

## 未验证

- 当前无真实浏览器和屏幕阅读器，Drawer 焦点陷阱、焦点恢复和 aria-modal 行为未签收。
- 上游默认关闭控件仍是无角色 div，当前依赖 Esc 路径兜底。
- Tabs 键盘与 ARIA 语义仍开放。

## 结论

应用 Drawer 的可访问对话框语义已补齐并纳入门禁；Tabs 完整语义仍是后续前端优先项，
R18 保持开发中。

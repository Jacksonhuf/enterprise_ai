# R03 Cognara 前端门禁作用域修复（2026-11-29）

## 问题

执行项目正式水合脚本 `scripts/import-source.py` 后，固定版本 WeKnora 前端源码补入
`frontend/src/` 的忽略路径。Cognara 的 A11Y 与键盘脚本此前遍历整个 `frontend/src`，
因此把上游 F/G 范围之外的大量 Vue 页面错误套用 Cognara 合同，产生与当前产品入口
无关的失败。

不能通过修改上游页面或放宽 Cognara 合同来消除失败。

## 实现

- 抽出 `scripts-local-import-closure.mjs`，从正式入口 `src/main.ts` 递归计算本地
  导入闭包，并纳入 CSS 依赖。
- `scripts-check-local-imports.mjs` 复用该闭包，继续严格拒绝缺失本地导入。
- A11Y 和键盘脚本只检查 Cognara 实际入口闭包内的 `.vue` / `.css` 文件，包括被
  闭包引用的共享组件。
- 上游源码仍由固定提交 SHA 水合，不修改、不复制为 Cognara 平行实现。

## 验证

| 检查 | 结果 |
|---|---|
| WeKnora 源码水合 | `cbdcebabf48c5ee2d6868b370326aa8341703f62` |
| 前端入口闭包 | 通过，66 文件 |
| A11Y 合同 | 通过，20 个闭包内文件 |
| 键盘合同 | 通过，19 个闭包内 Vue 文件 |
| UI 状态 | 通过，9 views + App shell / 52 anchors |
| 动作反馈 | 通过，21 anchors |
| 前端测试 | 通过，140 tests / 0 failed |
| Cognara `vue-tsc` | 通过 |
| Vite 生产构建 | 通过，3466 modules |
| Bundle | startup/largest JS 260328 bytes；total JS 800152 bytes |

## 边界

本修复只校正开发门禁作用域，不宣称上游页面已经完成 Cognara A11Y、视觉或产品验收。
A–E 与 WeKnora 专业页面仍按各自范围验收。

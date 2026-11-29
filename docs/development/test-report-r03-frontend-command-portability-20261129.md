# R03 前端标准命令可移植性专项报告

日期：2026-11-29（Asia/Shanghai）

## 问题

多个静态门禁脚本使用 `process.cwd()` 或 `resolve("frontend/...")` 定位源码：

- 在仓库根执行时正常；
- 通过标准 `cd frontend && npm run test:cognara` 执行时会拼成
  `frontend/frontend/src`，导致门禁失败。

同时 `npm run type-check` 仍使用全上游 `vue-tsc --build`，与 Makefile/CI 的正式
`tsconfig.cognara.json` 范围不一致。

## 实现

- accessibility、UI state、action feedback、announcement policy、keyboard 和 bundle
  脚本改为基于 `import.meta.url` 定位自身与源码/产物。
- `package.json`：
  - `type-check` 改为 `vue-tsc -p tsconfig.cognara.json --noEmit`；
  - 新增 `type-check:upstream` 保留原全项目检查入口。
- `test:cognara` 与 `check:cognara-bundle` 现在可分别从仓库根或 `frontend/` 标准包目录
  正确执行。

## 验证

在 `frontend/` 工作目录直接执行：

```text
npm run test:cognara
```

结果：

- 65 文件入口闭包；
- 23 视觉锚点；
- 21 文件 A11Y；
- 9 页面 + App shell / 50 状态锚点；
- 20 Vue 键盘文件；
- 21 动作反馈锚点；
- 播报去重；
- 136 tests passed，0 failed。

随后执行：

```text
npm run check:cognara-bundle
```

结果：

- startup/largest JS 260088 bytes；
- total JS 799912 bytes。

类型检查与生产构建：

- 直接执行 `vue-tsc -p tsconfig.cognara.json --noEmit` 通过。
- Vite 生产构建通过，3465 modules transformed。

## 限制

- 当前本地 `node_modules` 是此前外部 tarball 中断后保留的部分安装，缺少 `.bin` 链接；
  因此本轮通过包内直接入口验证类型检查和构建，完整干净 `npm ci` 仍需外部环境恢复。
- `type-check:upstream` 仍保留历史全项目检查，不作为允许合并的 Cognara 类型门禁。

## 结论

前端标准 npm 测试和 bundle 命令已不再依赖仓库根工作目录，CI 与开发者本地执行方式一致。

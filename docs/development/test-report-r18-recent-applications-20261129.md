# R18 应用页“全部应用 / 最近使用”专项报告

日期：2026-11-29（Asia/Shanghai）

## 范围

对照 Figma UI V1.1 节点 `4-2`，补齐应用页已有的“全部应用 / 最近使用”视图。
本轮只实现 F/G 应用入口交互，不新增分类字段、不替代后端授权，也不修改
`ontoexec/`。

## 实现

- 应用页使用 `AccessibleTabs` 增加“全部应用”和“最近使用”两个视图。
- 成功创建应用会话后，才把应用的最小展示信息写入本机最近使用记录，最多六项。
- 最近使用记录会校验应用标识、名称、描述和时间，去重并按最近打开顺序排列；
  损坏记录或受限存储环境直接降级为空，不阻断应用进入。
- 最近使用只是快捷入口，不是授权缓存。每次点击“进入应用”仍创建新会话并由后端
  重新判权；后端返回 403/404 时立即移除该快捷入口。
- 最近使用搜索在当前本机记录内过滤；空态可清空搜索并返回全部应用。
- 修复 `Governance.vue` 治理表格中错误的 `v-else` Template 链，该问题此前直接
  阻断真实生产构建。

主要文件：

- `frontend/src/cognara/recentApplications.ts`
- `frontend/src/cognara/recentApplications.test.ts`
- `frontend/src/cognara/views/Applications.vue`
- `frontend/src/cognara/views/Governance.vue`
- `frontend/scripts-check-accessibility.mjs`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

## 验证

通过：

- `node --import tsx --test src/cognara/*.test.ts scripts-tdesign-lifecycle.test.mjs scripts-tdesign-icon-offline.test.mjs`
  - 124 tests passed，0 failed。
- `node node_modules/vue-tsc/bin/vue-tsc.js -p tsconfig.cognara.json --noEmit`
  - 通过；这是 `Makefile` 使用的 Cognara 类型检查范围。
- `node node_modules/vite/bin/vite.js build`
  - 通过，3457 modules transformed。
- `node scripts-check-bundle.mjs`
  - startup JS 255532 bytes；largest chunk 255532 bytes；total JS 788448 bytes。
- 静态门禁：
  - 58-file entry import closure。
  - 23 visual foundation anchors。
  - 20 frontend CSS/Vue accessibility files。
  - 9 views / 46 UI state anchors。
  - 19 Vue keyboard files。
  - 21 action feedback anchors。
  - announcement deduplication policy。

真实 Chromium 交互通过：

1. 本地 Vite 页面经代理连接现有验证业务服务。
2. 以业务用户登录，进入“渠道补货助手”会话。
3. 返回应用页后选择“最近使用”，出现“本机最近使用 · 进入时重新鉴权”。
4. 按下 `ArrowLeft`，焦点从“最近使用”移动到“全部应用”，再按 Enter 激活。
5. 在最近使用中搜索不存在的名称，显示明确空态；点击“浏览全部应用”后清空搜索
   并恢复应用卡片。

## 限制

- `npm ci` 在外部 `xlsx@https://cdn.sheetjs.com/...` 的提取阶段长时间无进展，
  已安全停止；依赖锁文件未修改。不能宣称已从空目录完成一次干净安装。
- 全项目 `npm run type-check` 仍包含非当前 Cognara 入口的上游页面与测试；其
  `ResourceListToolbar.vue` 缺少 `@/stores/organization`，测试文件也未启用 Node
  类型。当前 CI 的正式 Cognara 范围按 `tsconfig.cognara.json` 已通过。
- 官方 `scripts-smoke.mjs` 需要本地平台二进制、`/tmp/cognara-dev` 约定及
  `playwright-core`；本轮用已安装浏览器人工自动化覆盖本功能，但不能替代完整
  R18 41 页像素/身份签收。

## 结论

“全部应用 / 最近使用”功能已实现并完成专项测试、类型检查、生产构建和真实浏览器
交互验证。R18 仍为开发中，下一优先项是分类筛选的数据归属确认、账户/租户切换
（依赖 R10）和完整 R18 浏览器门禁复跑。

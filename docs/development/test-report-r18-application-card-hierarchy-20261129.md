# R18 用户应用卡片信息层级与窄屏专项（2026-11-29）

## 设计依据

Figma 企业认知平台 UI V1.1，应用页节点 `4-2`。本轮只调整用户应用目录，
`/build/apps` 管理表格、发布状态和服务端授权范围不变。

设计目标：

- 类型标识先于应用名称，形成清晰阅读起点；
- 应用名称和用途是卡片主信息，授权说明降为辅助信息；
- “进入应用”保持明确的主操作；
- 宽屏卡片保持轻量悬浮与焦点反馈，390px 窄屏改为单列且不横向溢出；
- 每个进入操作具有包含应用名称的可访问名称。

## 实现

修改：

- `frontend/src/cognara/views/Applications.vue`
- `frontend/scripts-check-ui-states.mjs`
- `frontend/scripts-smoke.mjs`

行为与语义：

- 用户卡片改为“标准应用 → 应用名称 → 用途 → 进入操作/授权说明”的层级；
- 卡片使用 `aria-labelledby` 关联应用标题，并以 `aria-busy` 表示进入请求；
- “进入应用”变为“正在进入”时保留原按钮位置；
- 按钮可访问名称改为“进入应用：{应用名称}”，避免多卡片出现同名操作；
- 桌面端进入操作在左、授权说明在右；窄屏端主操作在前、辅助说明在后；
- 640px 以下卡片固定单列，消除最小网格宽度导致的横向溢出风险；
- 保留 `prefers-reduced-motion` 下关闭悬浮位移。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 通过，145 tests，0 failed |
| `vue-tsc -p tsconfig.cognara.json --noEmit` | 通过 |
| `vite build` | 通过，3454 modules |
| `scripts-check-bundle.mjs` | 通过；startup/largest 260556 bytes，total JS 793112 bytes |
| `git diff --check`（本轮目标文件） | 通过 |

真实 Chromium，Windows Chrome，本机 Go 验证服务：

| 视口 | 结果 |
|---|---|
| 1280×720 | 卡片 padding `22px 24px`；标题/类型/授权说明完整；页面无横向溢出 |
| 390×844 | 单列 `298px`；卡片 padding `20px`；DOM 顺序为按钮后辅助说明；页面无横向溢出 |

两档浏览器控制台 error 均为空。按钮可访问名称为
“进入应用：渠道补货助手”，标题 ID 与卡片 `aria-labelledby` 一致，
常态 `aria-busy=false`。

截图：

- [1280×720](D:/congnara/enterprise_ai/docs/development/artifacts/r18-applications-card-1280.png)
- [390×844](D:/congnara/enterprise_ai/docs/development/artifacts/r18-applications-card-390.png)

## 边界

- 本轮没有实现 Figma 中依赖分类元数据的“全部分类”筛选；
- 没有把 `updated_at` 冒充最近使用时间；
- 未新增或替换后端接口，授权仍由现有 F/G 查询与进入会话接口决定；
- 本轮是单页视觉与交互专项闭环，R18 全页面逐帧签收仍未完成。

## 结论

用户应用卡片已按 Figma 方向完成信息层级、主操作、可访问名称和窄屏收口。
R18 保持开发中。

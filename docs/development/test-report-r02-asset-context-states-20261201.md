# R02 / R11 资产执行上下文失败与空态（2026-12-01）

## 认领范围

- 任务：`remaining-work-and-delivery-plan.md` 中 R02（页面状态矩阵）与 R11/R18 目录 UX 的可闭环切片。
- 边界：统一前端 `frontend/src/cognara`  only；不改 `ontoexec/`、`modules/ontologymodel/`。
- 前置：#344 已展示 A4 上下文字段；本切片补齐加载失败与无上下文时的 fail-closed 呈现。

## 交付

- `References.vue`：资产详情抽屉不再静默吞掉上下文请求错误；错误态可重试；导航取消（Abort）不误报。
- 无错误且无上下文字段时给出明确 warning，避免把“未加载”当成“已就绪”。
- `isAssetContextAbort` 单元覆盖。

## 验证

- `node --import tsx --test src/cognara/assetContextPresentation.test.ts` — pass
- `npm run test:cognara` — 160 pass
- `npx vue-tsc --noEmit -p tsconfig.cognara.json` — pass

## 非关项

- 不关闭 R02 全页面状态矩阵或 Figma 签收。
- 不宣称真实 SSO / A–E / 生产 UAT。

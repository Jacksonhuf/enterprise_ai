# R12/R02/R18 前端接口页面专项（2026-11-29）

## 范围

本轮只继续 F/G 统一前端，不新增 A—E 专业页面、不改数据库和身份协议。

设计依据：

- `modules/ontologymodel/docs/02-product-design/02_platform_product_design_v1.1.md`
  第 10、11、14、15 节。
- `docs/development/fg-ae-contracts.md` 的 FGX-08 EvidenceResponse。
- `docs/development/fixtures/r02-page-api-acceptance-matrix-v1.45.json`。
- 用户提供的 Figma UI V1.1 三个已核对节点。

## 实现

### R12 证据与来源

聊天页不再写死业务时点和供应链来源格式，按冻结 `EvidenceResponse` 展示：

- 执行编号与执行状态；
- `actual_dependencies` 实际依赖及版本；
- `source_references` 全部来源字段；
- `calculation_basis` 的计算口径、步骤、规则、摘要等字段；
- `redactions` 脱敏说明；
- 现有 limitations 继续使用警告提示。

新增 `evidencePresentation` 纯函数和异常输入降级测试。页面仍只消费 Go
`/api/v1/cognitive/evidence/{execution_id}`，不直连 D/E。

### R02 G4 服务状态

按验收矩阵补齐 `/governance/operations?tab=services`：

- Tab 名称为“服务状态”；
- 页面兼容旧 `tab=status`；
- 实际数据接口使用现有
  `GET /api/v1/cognitive/governance/status`，不构造不存在的
  `/governance/services`；
- 更新 R02 v1.45 矩阵中的实际 API 登记。

### R18 页面与门禁

- Figma 路由映射把会话参数修正为必填，并增加与 `router.ts` 的真实路由存在性校验。
- 浏览器脚本改用当前可访问名称，并等待实际 Tab 面板、Drawer 初始焦点和目录加载。
- 新增浏览器断言：证据 Drawer 必须出现实际依赖、来源引用和计算口径；
  服务状态路由必须可访问。
- 统一 Drawer 窄屏宽度限制为 `100vw`，修复 390px 发布审阅只截到左侧空白的问题。
- 重新采集并视觉核对 41 个 R18 抽页，更新 PNG 基线和 manifest。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run test:cognara` | 150 tests，0 failed |
| Cognara TypeScript | 通过 |
| Vite production build | 通过，3456 modules |
| bundle | startup/largest 261670 bytes，total JS 800694 bytes |
| Figma route map | 3 nodes、9 unbound routes、41 spots |
| API/UI state gates | 113 anchors |
| Chromium smoke | 通过，含证据 Drawer、服务状态路由、8 次 SPA/Drawer 生命周期 |
| 41-page capture + pixel gate | 通过，41/41 diff=0 |
| R18 manifest/status matrix | 通过，41 spots、17 design entries |
| `git diff --check` | 通过 |

Chromium 中 `/apps/wrong-app/chat/...` 故意触发一次
`/api/v1/sessions?app_id=wrong-app` 404，用于验证错误态和“重试进入会话”；
脚本明确只忽略这一通用资源提示，其他 pageerror/console error 仍失败。

## 状态结论

- R12：证据页面对接冻结接口的展示切片完成；真实模型、真实 A—E 和生产身份仍待闭环。
- R02：G4 服务状态路由和 API 登记切片完成；整项仍保持开发中。
- R18：41 页自动采集和像素门已恢复绿色；真实 Figma 逐字段人工签收和最终 UAT 仍待。
- R03/R09/R10/R14/R16/R17/R22 的既有外部依赖和整项关项不因本轮通过而关闭。

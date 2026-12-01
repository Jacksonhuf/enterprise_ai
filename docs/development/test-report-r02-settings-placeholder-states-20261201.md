# R02 设置占位页空/错/加载/拒绝状态矩阵（2026-12-01）

## 覆盖

`/settings/:section` 的管理员只读占位页此前只有 `tenant`、`profile`、`public` 进入
浏览器状态门禁，其余 10 个管理员分区没有 denied/error/loading 证据。本轮把它们接入
同一个 `settingsSectionFailureStates` 门禁：

```text
/settings/model-catalog  denied / error / loading
/settings/mcp            denied / error / loading
/settings/skills         denied / error / loading
/settings/websearch      denied / error / loading
/settings/credentials    denied / error / loading
/settings/storage        denied / error / loading
/settings/vectorstore    denied / error / loading
/settings/queues         denied / error / loading
/settings/system         denied / error / loading
/settings/api-keys       denied / error / loading
```

门禁对只读占位页的断言改为：不存在“保存”按钮（`count() === 0`）；可编辑的
`profile`/`public` 仍断言保存禁用与“无法编辑”；`tenant` 保持原有跳过逻辑。

## 执行

- 本机 `cognara-dev --demo`（18080）+ `vite preview`（14173）+ 本机 Google Chrome；
- 受控 HTTP：拦截对应分区 `GET /api/v1/cognitive/settings/<section>`，分别返回 403
  `AUTHORIZATION_DENIED`、503 `UNAVAILABLE`，并挂起响应以观察加载态；
- 结果：13 个分区 × 3 态 = 39 项全部通过，`pageerror` 与非预期 console 错误为零。

机器报告：[r02-settings-placeholder-state-matrix-v1.json](fixtures/r02-settings-placeholder-state-matrix-v1.json)。

截图（1280×720）：

- [model-catalog 拒绝](artifacts/r02-settings-model-catalog-denied-1280.png)
- [model-catalog 错误](artifacts/r02-settings-model-catalog-error-1280.png)
- [model-catalog 加载](artifacts/r02-settings-model-catalog-loading-1280.png)
- [mcp 拒绝](artifacts/r02-settings-mcp-denied-1280.png)
- [mcp 错误](artifacts/r02-settings-mcp-error-1280.png)
- [mcp 加载](artifacts/r02-settings-mcp-loading-1280.png)
- [skills 拒绝](artifacts/r02-settings-skills-denied-1280.png)
- [skills 错误](artifacts/r02-settings-skills-error-1280.png)
- [skills 加载](artifacts/r02-settings-skills-loading-1280.png)
- [websearch 拒绝](artifacts/r02-settings-websearch-denied-1280.png)
- [websearch 错误](artifacts/r02-settings-websearch-error-1280.png)
- [websearch 加载](artifacts/r02-settings-websearch-loading-1280.png)
- [credentials 拒绝](artifacts/r02-settings-credentials-denied-1280.png)
- [credentials 错误](artifacts/r02-settings-credentials-error-1280.png)
- [credentials 加载](artifacts/r02-settings-credentials-loading-1280.png)
- [storage 拒绝](artifacts/r02-settings-storage-denied-1280.png)
- [storage 错误](artifacts/r02-settings-storage-error-1280.png)
- [storage 加载](artifacts/r02-settings-storage-loading-1280.png)
- [vectorstore 拒绝](artifacts/r02-settings-vectorstore-denied-1280.png)
- [vectorstore 错误](artifacts/r02-settings-vectorstore-error-1280.png)
- [vectorstore 加载](artifacts/r02-settings-vectorstore-loading-1280.png)
- [queues 拒绝](artifacts/r02-settings-queues-denied-1280.png)
- [queues 错误](artifacts/r02-settings-queues-error-1280.png)
- [queues 加载](artifacts/r02-settings-queues-loading-1280.png)
- [system 拒绝](artifacts/r02-settings-system-denied-1280.png)
- [system 错误](artifacts/r02-settings-system-error-1280.png)
- [system 加载](artifacts/r02-settings-system-loading-1280.png)
- [api-keys 拒绝](artifacts/r02-settings-api-keys-denied-1280.png)
- [api-keys 错误](artifacts/r02-settings-api-keys-error-1280.png)
- [api-keys 加载](artifacts/r02-settings-api-keys-loading-1280.png)

## 未通过的既有完整冒烟（与本轮改动无关）

完整 `scripts-smoke.mjs` 在未改动的 `main` 基线上同样失败，因此本轮 R02 门禁无法经完整
冒烟的主流程执行，改用同一 helper 的独立运行器验证：

- 编辑器能力引用的“选择认知资产”搜索：输入框已写入“不存在的资产”，但 `pickerRows` 未随
  `pickerQuery` 过滤，等待“没有匹配的可选项”超时；
- 即使跳过该步骤，治理授权撤销流程的 `DELETE /governance/grants/` 响应等待在本地 demo
  后端也超时。

这两项属于既有 E2E 脚本与本地环境/交互问题，未在本轮修改产品代码。完整冒烟待在与 CI
一致的环境中重跑后再关闭。

## 边界

- 只读占位页的“加载/错误/拒绝”是受控 HTTP 状态，不代表真实配置服务、真实身份或真实
  A–E/F-G 后端；
- 不覆盖占位分区的真实连接或启用，R17 仍需逐项接入；
- R02 整体仍开放：全页面 `EMPTY_ERROR_LOADING_ALL_STATES`、Figma 逐页签收与读屏仍待完成。

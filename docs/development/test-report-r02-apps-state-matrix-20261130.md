# R02 应用门户空/错/加载三态矩阵（2026-11-30）

## 范围

对 PAGE-001 应用门户 `/apps` 增加真实 Chromium 三态：

- 空：应用 API 返回空分页；
- 错误：应用 API 返回受控503；
- 加载：应用 API 挂起未完成。

## 实现与修正

- 三态通过 Playwright 仅拦截应用列表 API，身份、运行时状态和偏好仍走真实 F/G；
- 错误态隐藏列表/空态，只显示错误、重试动作、搜索和视图壳；
- 加载态延迟空态，只显示加载指示，避免误报“没有应用”；
- 主动注入的503只对应用页该次请求做精确控制台豁免，其它 pageerror/console error
  继续失败；
- 空/错/加载分别输出截图，并生成机器可读状态报告。

## 验证

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit                     PASS
npm run build                        3459 modules PASS
真实 F/G + Chromium 全门禁            PASS
应用门户 empty/error/loading          3/3 PASS
```

截图：

- [空态](artifacts/r02-apps-empty-1280.png)
- [错误态](artifacts/r02-apps-error-1280.png)
- [加载态](artifacts/r02-apps-loading-1280.png)

机器报告见 [r02-apps-state-matrix-v1.json](fixtures/r02-apps-state-matrix-v1.json)。

## 边界

本批只完成应用门户三态，`EMPTY_ERROR_LOADING_ALL_STATES` 仍未覆盖全部页面。
错误注入是本地测试，不是真实 DNS/超时/DB故障；不代表 Figma签收、真实身份、
真实A–E、MySQL多实例或生产UAT。R02保持开放。

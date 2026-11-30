# R02 应用/资产/服务列表三态矩阵（2026-11-30）

## 覆盖

在应用门户三态基础上扩展到认知资产和认知服务目录，共3个列表路由、9个状态：

```text
/apps      empty / error / loading
/assets    empty / error / loading
/services  empty / error / loading
```

身份、运行时状态和偏好继续走真实 F/G；仅按页面精确拦截目标列表 API。

## 状态不变量

- Empty：显示“暂无可引用内容”或“当前没有可用应用”；
- Error：显示受控错误和重试动作，不叠加空态；
- Loading：显示加载指示，不提前显示空态；
- 故意注入的503仅精确豁免该测试请求的控制台错误，其它错误继续失败；
- 每态独立保存截图，机器报告记录 route/state/passed。

本轮修复 References 页在搜索防抖未完成时 `collection.loading=false` 而顶层
`loading=true`，导致加载阶段提前显示空态的问题。

## 验证

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit                     PASS
npm run build                        3459 modules PASS
真实 F/G + Chromium 全门禁            PASS
列表三态                              9/9 PASS
```

截图：

- [应用空态](artifacts/r02-apps-empty-1280.png)
- [应用错误](artifacts/r02-apps-error-1280.png)
- [应用加载](artifacts/r02-apps-loading-1280.png)
- [资产空态](artifacts/r02-assets-empty-1280.png)
- [资产错误](artifacts/r02-assets-error-1280.png)
- [资产加载](artifacts/r02-assets-loading-1280.png)
- [服务空态](artifacts/r02-services-empty-1280.png)
- [服务错误](artifacts/r02-services-error-1280.png)
- [服务加载](artifacts/r02-services-loading-1280.png)

机器报告见 [r02-list-state-matrix-v1.json](fixtures/r02-list-state-matrix-v1.json)。

## 边界

这仍是本地受控HTTP故障，不是真实DNS/超时/数据库故障；没有覆盖全部页面、真实身份、
真实A–E、人工读屏、Figma签收或生产UAT。`EMPTY_ERROR_LOADING_ALL_STATES`继续开放，
R02不关闭。

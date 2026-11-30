# R18 真实 F/G 宿主 Chromium 新状态回归（2026-11-30）

## 环境

此前 Windows 主机构建 `cognara-dev` 因缺少 `pg_query` 原生编译条件而登记
`NOT_RUN`。本轮使用：

- WSL Ubuntu 24.04；
- GCC 13.3.0；
- 工作区固定便携 Go 1.27.4 Linux amd64；
- `CGO_ENABLED=1`、`-tags=nomsgpack`；
- Windows Chrome 143 / `playwright-core`；
- 真实 F/G Go 开发宿主 `cognara-dev`，demo 身份及测试认知依赖。

宿主构建产物 `/tmp/cognara-dev` 成功生成，完整 Chromium 门禁通过。

## 新增浏览器断言

在既有完整门禁中加入：

- `/apps` 的“全部分类”组合控件可见；
- 分类输入 disabled/readonly，值为“全部分类”，未伪装为可用筛选；
- 账户菜单中的“切换组织”按钮 disabled，并带有 R09/R10 依赖说明；
- 点击“取消”后账户面板卸载，焦点返回账户菜单；
- 原有关闭按钮、Tab/Shift+Tab 焦点环绕、Escape 恢复焦点继续通过。

## 实际结果

```text
node --check scripts-smoke.mjs                         PASS
npm run test:cognara                                   159/159 PASS
npm run test:cognara-browser                           PASS
```

完整 Chromium 门禁覆盖：

- 登录与演示身份；
- 聊天 Enter/Shift+Enter、业务结果；
- 13 条主要路由；
- 41 个 R18 抽页及宽/窄视口；
- 8 轮 RadioGroup resize、Drawer 与 SPA 卸载周期；
- 公共公告刷新；
- 服务输入/输出契约和原始定义；
- 历史发布恢复、发布差异与真实发布；
- 模板复制、授权审阅/撤销、异常生命周期、审计追踪；
- 账户/偏好隔离及新增 UI 状态；
- 无组件解析错误或页面运行时错误。

## 验收边界

这是真实 F/G Go 宿主 + Chromium 的本地集成回归。身份仍是显式 demo，认知依赖和
上游数据仍为测试配置；因此不登记为真实 SSO、真实 A/B/C、商业模型、MySQL
多实例、生产 UAT 或生产可用。R18/R22 整项不关闭。

# R18 Windows Chromium 浏览器门禁（2026-11-30）

## 目的

在最新 `main` 上完成真实浏览器回归，覆盖登录、聊天、发布、授权、异常生命周期、
41 个 R18 抽页、窄屏和反复 SPA 导航，避免仅依赖静态文本门禁。

## 环境

- Windows Node 24.12.0；
- Playwright Chromium 143.0.7499.4；
- Windows Vite preview；
- WSL Linux `cognara-dev` 后端，通过 Windows Chromium 访问；
- 本地 JSON Demo 状态，不连接生产身份、MySQL、真实模型或 A/B/C。

## 发现与修复

首次真实浏览器运行在发布审阅处失败。诊断显示原生 textarea 值已改变，但测试在
TDesign 受控状态刷新前就点击检查，审阅仍显示“配置与当前发布一致”。这属于测试
时序问题，不是产品发布逻辑错误。

修复：

- 使用真实键盘全选、逐字输入和 Tab；
- 等待“保存草稿”按钮由 `ApplicationDraft.canSave` 实际启用后再执行检查；
- 增加 Windows Chromium + WSL 后端测试模式；
- WSL 后端退出时按唯一临时数据路径终止 Linux 子进程并清理临时文件，
  防止测试失败后端口和进程残留。

## 结果

```text
PASS Chromium
13 routes
41 R18 spot pages
8 RadioGroup resize/drawer/SPA unmount cycles
20 repeated SPA/detail transitions
```

覆盖成功流程包括：

- 登录、聊天 Enter/Shift+Enter、业务结果；
- 发布审阅、配置差异、历史恢复、不可变发布和模板复制；
- 用户授权、进入应用、撤销隔离；
- 服务输入/输出契约和原始定义；
- 保存密度/时区、重载和账户隔离；
- 全页面错误、审计、异常生命周期和窄屏；
- 无组件错误或运行时错误。

配套静态门禁：

```text
test:cognara                 155/155 PASS
vue-tsc                      PASS
Vite production build        PASS, 3458 modules
```

## 边界

- 本结果证明代码/浏览器交互和抽页基线可运行；
- 不代表 Figma 最终逐页人工像素签收；
- 不覆盖真实 SSO、真实 MySQL/A-B-C、商业模型、联合 UAT 或生产网络；
- R18 继续保持开发中。

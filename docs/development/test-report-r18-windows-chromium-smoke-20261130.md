# R18 Windows Chromium 冒烟（2026-11-30）

## 目的

在最新 `main` 上运行真实 Go `cognara-dev`、真实 Cognara 生产构建和 Windows
Chrome，验证 R18 页面集合、交互生命周期、窄屏导航与可访问性状态。该检查覆盖
浏览器真实 DOM 和页面错误门禁，不替代 Figma 逐页像素签收。

## 环境

- 后端：WSL Linux Go 1.27.4，`CGO_ENABLED=1`，`-tags=nomsgpack` 临时构建；
- 前端：Vite 生产构建，3458 个模块；
- 浏览器：`C:\Program Files\Google\Chrome\Application\chrome.exe`；
- 启动：临时 Windows Launcher 调用 WSL 中的 `cognara-dev`；
- 临时 Launcher 与 Linux 二进制均在验证后移出工作区。

## 通过范围

```text
登录
聊天 Enter / Shift+Enter
业务结果与证据
13 routes
41 R18 spot pages and narrow variants
8 RadioGroup resize / drawer / SPA unmount cycles
公共公告 literal rendering / reload
服务输入输出契约及原始定义
历史版本恢复 / reload / 当前快照保护
发布检查 diff / unchanged baseline / real publish
独立模板选择器 / preview / versioned copy
授权 entry / revoke isolation
failure / audit trace / 20 repeated SPA/detail transitions
exception lifecycle
density / timezone / reload / account isolation
无 component error、pageerror 或未捕获运行时错误
```

脚本最终输出：

```text
PASS Chromium: login, chat Enter/Shift+Enter, business result, 13 routes,
R18 spot pages, 8 RadioGroup resize/drawer/SPA unmount cycles,
public notice/reload, service contract, historical restore, publish,
template copy, grant/revoke, audit trace, exception lifecycle,
settings isolation, no component/runtime errors
```

静态与构建门禁：

```text
npm test:cognara: 155/155
Cognara type-check: passed
Vite production build: 3458 modules transformed, passed
```

## 边界

- 使用本地演示身份与本地 Go 服务，不是共享生产 SSO/JWT；
- 不证明真实 A/B/C、商业模型、MySQL 多实例或联合 UAT；
- 未完成 Figma 41 抽页逐像素人工签收；R18 保持开发中；
- 不把无 pageerror 等同于所有浏览器/网络组合永久无故障。

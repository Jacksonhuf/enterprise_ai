# R02/R18 Figma 路由映射门禁测试报告（2026-11-29）

## 目标

把用户提供的 Figma UI V1.1 原型从人工说明提升为可机器校验的设计追踪数据，
同时明确它不是 Figma API 自动同步源，避免把未核对的页面伪装成已绑定设计。

## 实现

新增：

- `frontend/r18-figma-route-map.json`
- `frontend/scripts-check-r18-figma-map.mjs`

并接入：

- `npm run check:r18-figma-map`
- `npm run test:cognara`

映射记录：

| Figma 节点 | 页面 | 路由/界面 | 已验证状态 |
|---|---|---|---|
| `4-2` | 应用 | `/apps` 应用目录 | 默认、筛选空态、最近使用、窄屏 |
| `34-3404` | 应用配置 | `/build/apps/:appId/edit` | 默认、选择器空态/恢复、未保存确认、发布审阅 |
| `35-3354` | 账户与租户切换 | 全局账户面板 | 打开、焦点循环、管理员企业管理、窄屏 |

规则：

- 设计文件键固定为用户提供的企业认知平台 UI V1.1；
- `api_sync=false`，明确当前是人工只读基线；
- 每个绑定节点检查角色、视口、状态和源码入口；
- 没有 node-id 的 9 类路由保持显式 UNBOUND，并记录原因；
- 页面名称、路由、界面和状态不得暴露内部任务编号。

## 验证

| 检查 | 结果 |
|---|---|
| `npm run check:r18-figma-map` | 通过：3 个绑定节点、9 个显式未绑定路由、41 个烟测页面 |
| `npm run test:cognara` | 通过，145 tests，0 failed |
| 前端入口闭包 | 通过，58 files |
| A11Y/UI/键盘/反馈/播报门禁 | 通过 |
| `node --check scripts-check-r18-figma-map.mjs` | 通过 |
| `git diff --cached --check` | 通过 |

## 边界

- 该门禁验证映射结构和源码入口，不代表 Figma 像素签收；
- 未提供的 Figma node-id 不猜测、不补齐为虚构关联；
- 当前设计文件仍是人工只读基准，没有 Figma API 自动同步；
- R02/R18 整体保持开发中。

## 结论

三个已核对 Figma 节点已具备机器可校验的路由级追踪，
未绑定页面也保持可审计的开放状态。

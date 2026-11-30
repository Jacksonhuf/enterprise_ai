# R18 运行环境提示可信性修复（2026-11-30）

## 问题

共享壳层此前无条件显示“验证环境 · 合成数据 · 2026-04-02历史时点”。该文案没有读取
`GET /api/v1/cognitive/runtime-status` 的 `mode` 或 `catalog_source`，会在环境变化后
继续把页面标成验证环境，也无法区分目录来源。它违反了本地、Mock、真实组件和生产
环境必须显式区分的要求。

## 实现

- 仅使用现有 `runtime-status` 响应中的 `mode`、`catalog_source` 和
  `models_configured`；未新增后端接口、权限、数据库或业务契约。
- `validation` 显示“验证环境 · 非生产数据 · 数据时点以执行证据为准”；不再写死
  合成数据范围或某个历史日期。
- 只有显式 `production` 才显示生产环境文案，但不据此声称生产验收通过。
- 缺失、空值或未知 `mode` 失败关闭为“运行环境未声明 · 请勿视为生产数据”。
- 目录来源只映射已存在的 `FG_VALIDATION`、`DE_BRIDGE`、`ABC_A4`；其他值显示
  “目录来源未声明”。
- 状态点分别使用验证、生产、未知三种颜色，原有 Cognara 雾灰/静蓝布局保持不变。
- 账户退出、重新登录或运行时响应失效时清除环境和目录状态，避免旧账户信息残留。

## 验证

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit -p tsconfig.cognara.json PASS
npm run build                        3459 modules PASS
npm run check:cognara-bundle         266790/266790/808971 bytes PASS
```

新增4项确定性回归，覆盖验证、显式生产、未知/缺失模式及目录来源映射。

另使用已构建前端、最小本地 HTTP 夹具和真实 Chromium 验证共享壳层可随
`runtime-status` 从 validation 切换到 unknown 再切换到 production，并同步更新
目录文案和状态点。该浏览器验证是本地夹具联调，不是真实 Go/D/E、真实身份、
A/B/C、MySQL、Figma 人工像素签收或生产验收。

## 未执行与边界

完整 `cognara-dev` 浏览器烟测未执行：当前 Windows 环境缺 `pg_query` 原生构建条件，
Go 二进制编译未通过。该结果登记为 NOT_RUN，未计入本轮通过项。真实 SSO、
A/B/C、商业模型、MySQL、读屏与联合 UAT 继续开放，R18 不因本轮修复关闭。

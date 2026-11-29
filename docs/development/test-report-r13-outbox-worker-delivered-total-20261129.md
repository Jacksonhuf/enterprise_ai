# R13 Outbox Worker 累计投递观测修复（2026-11-29）

## 环境基线

- 官方 Go 1.27.4 Windows amd64：
  SHA-256 `178ab98950ac69ab25069307dc6ade79f3816e414cce95b4da166a115cde1e7e`。
- 官方 Go 1.27.4 Linux amd64：
  SHA-256 `7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840`。
- Windows 默认 `CGO_ENABLED=0`，WeKnora 的 PostgreSQL 解析依赖无法编译；使用 WSL
  Ubuntu 现有 GCC 13.3 与 Linux 工具链执行正式 `nomsgpack` 测试。
- 通过仓库正式脚本 `scripts/import-source.py` 水合固定提交
  `cbdcebabf48c5ee2d6868b370326aa8341703f62` 的缺失源码；产品文件未被覆盖。

## 失败与根因

常规 API 测试首次出现：

`TestOutboxWorkerUpdatesReconcileSnapshot: worker did not record reconcile snapshot`

worker 每 30ms 运行。首个成功 tick 产生并持久化 reconcile 快照，但后续空闲 tick 会把
`last_tick_delivered` 正常写回 0。测试轮询时要求“已持久化快照”和“最后一个瞬时 tick
仍投递 1 条”同时成立，稳定命中后续空闲 tick 窗口，属于观测语义竞态。

## 实现

- worker 状态增加进程生命周期累计值 `delivered_total`。
- `last_tick_delivered` 继续表示最近一次 tick，保留现有实时语义。
- `delivered_total` 只在实际投递数大于 0 时累加，空闲 tick 不清零。
- runtime-status 的 `outbox_worker` 暴露累计值。
- reconcile 测试改为读取持久快照并验证累计投递成功。
- 新增 `TestOutboxWorkerDeliveredTotalSurvivesIdleTick`，固定“最后 tick 归零但累计值
  保持”的不变量。

## 验证

| 检查 | 结果 |
|---|---|
| 专项测试重复 5 轮 | 通过 |
| Runtime 非竞态测试 | 通过，2.438s |
| API 非竞态全包 | 通过，33.735s |
| Runtime `-race` | 通过，6.979s |
| API `-race` 全包 | 通过，76.280s |
| `cognara-dev` `nomsgpack` Linux 构建 | 通过 |
| `gofmt` / `git diff --check` | 通过 |

## 真实进程联调

使用构建后的 Linux `cognara-dev`、Windows Vite 代理和真实 Chromium 完成主路径验证：

- Windows 可经 `127.0.0.1:18080` 访问 WSL 服务，`/ready` 返回
  `status=UP`、`persistence=UP`、`outbox_pending=0`。
- 业务用户进入 `渠道补货助手`，创建真实会话并提交 SO1002 目标数量 350。
- 页面得到权威结果：芯片原始缺口 276.6；四行结果表和证据 Drawer 均成功加载。
- 管理员进入身份与权限、切换用户组、进入平台运行与运营，真实列表和运行状态可见。
- 390×844 下治理入口保持 `aria-current=page`，侧栏宽度 64px。
- 真实进程的 runtime-status 已返回 `outbox_worker.delivered_total=0`，当前 worker 未启用。

该联调使用本地合成验证服务和历史时点数据，不代表生产模型、真实 A–E、生产数据库或
联合 UAT 已验收。

## 边界

本轮没有连接真实 MySQL/PostgreSQL、外部事件接收方或生产环境，不改变
outbox 持久化协议，也不代表 R13/R21 整项已完成。该累计值仅在单进程生命周期内有效，
重启后的累计口径尚未定义。

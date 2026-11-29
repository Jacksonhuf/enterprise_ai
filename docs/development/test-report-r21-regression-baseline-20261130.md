# D/E 回归基线与完成缓存启动恢复（2026-11-30）

## 目的

在最新 `main@973c8b5`（PR #328）上恢复 D/E 的可重复回归基线。本轮只修复损坏
完成缓存阻塞启动的真实缺陷，并同步已变化的安全、事件和正式响应测试夹具；不新增
业务能力，不提升 R01—R22 的验收状态。

## 产品修复

- 启动时完成缓存不可读或结构非法，`fg_api` 保留原文件供人工检查，记录不含路径或
  原始异常内容的告警，并继续启动；
- 异步任务核对无法用损坏缓存证明成功，因此按既有语义将 PENDING/RUNNING 任务标记
  FAILED，保留 `recovery_required=true`，禁止自动重放；
- 健康检查仍将损坏完成缓存报告为 UNAVAILABLE，不以启动成功伪装数据可用。

## 测试基线同步

- 隔离主体使用合法且不同的 tenant/user/application 组合；切换主体后的直接执行
  重新签发对应 context receipt；
- 审计/用量回调返回与请求一致的 `ACCEPTED` 回执；
- outbox 并发测试按现行 `(kind,event_id)` 本地去重语义断言；
- 服务结果夹具补齐正式 `step_id/execution_id/status`；
- 完成事件两阶段持久化测试区分“待入队标记保留”和“已入队但确认回写失败”；
- 真实 uvicorn SIGKILL 测试显式初始化隔离数据面，并保留测试进程既有依赖路径；
- 模拟线程测试清理不能自行退出的占位 worker，避免污染后续全局 draining 状态。

## 本地验证

环境为 WSL Python 3.12、临时测试依赖目录，使用仓库内真实 D/E 模块、TestClient、
真实本地 TCP/uvicorn 子进程及临时 JSON/SQLite 数据目录。

```text
python3 -m pytest -q
collected: 726
round 1: PASS
round 2: PASS
round 3: PASS
```

三轮均为同一套全量测试，验证修复后的 worker 状态不会跨用例泄漏。剩余告警仅为：

- Starlette TestClient/httpx 弃用；
- FastAPI `on_event` 弃用；
- jsonschema `RefResolver` 弃用。

## 边界

- 本轮不含真实 MySQL、真实 G1/G2、生产身份、生产网络/TLS、多实例或生产 UAT；
- GitHub Actions 仍受仓库账户账单/支出限制阻塞，不能把本地三轮通过登记为 CI 通过；
- 不据此关闭 R11/R13/R14/R21 或任何生产验收任务。

# R20 并行读取隔离与容量修复（2026-11-30）

## 环境与范围

- Docker Desktop 隔离 `mysql:8.4`，服务端 8.4.13；
- WSL Linux Go 1.27.4，CGO 启用，`-tags=nomsgpack`；
- MySQL 默认连接池 4/2，未通过放大连接池规避门禁；
- 未连接生产 MySQL，也未宣称生产 SLO、双实例网络或联合 UAT 已验收。

## 根因

MySQL Store 的每次读取已经使用独立只读事务和一致性快照，但 `Store.read`
仍先获取进程级写锁。结果所有并发消息读取在应用进程内排队，32-worker
消息历史测试稳定约 17 秒，超过原 15 秒门禁。

同时，每个认证请求和 `/ready` 都会完整重建关系域。高并发探针因此产生不必要
的全域读取，读取事务在 5 秒期限后返回 503。原 `/ready` 还会读取完整 State
仅为了统计 pending outbox。

## 实现

- SQL Store 读取不再经过进程级 mutation mutex；一致性仍由数据库只读事务保证。
- 文件/内存 Store 继续使用原互斥锁，保持原有原子快照语义。
- 会话访问新增按 `tenant_id + session_id` 定向读取，仅加载当前会话、
  其消息、绑定应用和可见性所需授权；不再重建其他会话。
- 认证中间件与内部服务入口改用轻量 schema/version 可用性探测；
  `Check()` 的完整结构校验仍保留供专项与显式检查使用。
- `/ready` 使用轻量探测，并有界读取 schema9 outbox 计数；schema1–8 只解析
  State 中的 outbox 根。
- 未修改容量阈值、未跳过测试、未改变权限或消息历史返回语义。

## 验证

真实 MySQL 8.4 schema8 完整 R20 矩阵：

```text
TestR20Schema8*   PASS 726.447s
```

消息历史阶梯：

```text
32 workers  173.581684ms
64 workers  505.246706ms
96 workers  638.220343ms
```

治理用量阶梯：

```text
32 workers  1.964763962s
64 workers  4.376504529s
96 workers  8.32139343s
```

`TestR20Schema8ParallelReadyAcrossDualHosts` 的 48 个并发 `/ready` 探针通过。

相关真实 MySQL 语义回归：

| 用例 | 结果 |
|---|---|
| `TestR07Schema8RevokedHistoryRedaction` | PASS |
| `TestR20Schema8ParallelMessageLoadReads` | PASS |
| `TestR20Schema8AgentChatPersistsRelationalMessages` | PASS |
| `TestR20Schema8DualHostContinueStreamReplay` | PASS |
| `TestR20Schema8DualHostContinueStreamMissingMessage` | PASS |

schema9 outbox 回归：

| 包 | 用例 | 结果 |
|---|---|---|
| API | 双主机 worker lease、第二 worker 跳过、turn/outbox co-commit、reconcile、DELIVERED 回写 | PASS，124.773s |
| applications | schema9 apply/plan、session writer co-commit | PASS，43.344s |

无 MySQL 回归与竞态：

```text
internal/platform/api          PASS 34.552s
internal/platform/applications PASS 0.857s
go test -race api+applications PASS
```

## 边界

- 本次是 Docker Desktop 单容器隔离 MySQL 的真实组件容量测量，不是正式 SLO；
- 连接池默认仍为 4/2，生产容量和 SLO 仍需团队在目标环境定标；
- 不包含生产多机网络、TLS、生产身份、真实 A–E、商业模型或联合 UAT；
- R20 继续保持开发中。

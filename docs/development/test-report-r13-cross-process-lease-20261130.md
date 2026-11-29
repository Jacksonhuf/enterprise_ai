# R13 跨进程 outbox worker 租约（2026-11-30）

## 目的

此前 worker lease 专项使用同一测试进程内的多个 Store/连接池，不能证明两个
独立进程竞争同一 MySQL advisory lock 的行为。本轮使用测试二进制子进程补足
跨进程竞争与进程崩溃释放场景。

## 实现

- 父测试使用独立子进程启动同一个测试二进制 helper；
- 子进程打开自己的 MySQL 连接池并获取 `cognara_outbox_worker` advisory lock；
- 子进程通过 `LOCKED` 标准输出握手告知父进程已持锁；
- 父测试使用另一连接池调用 `PingOutboxWorkerLease`，必须观察到锁不可用；
- 子进程收到 stdin EOF 后正常释放锁并退出，父进程必须可以接管；
- 另一用例强制 `Kill` 持锁子进程，父进程等待连接失效后必须可以接管；
- 不使用生产 DSN，不输出数据库凭据。

## 真实 MySQL 验证

环境：Docker Desktop 隔离 `mysql:8.4`（8.4.13），WSL Go 1.27.4/CGO，
默认连接池 4/2。

```text
TestOutboxWorkerLeaseExclusiveUnderContention   PASS 13.12s
TestOutboxWorkerLeaseExclusiveAcrossProcesses   PASS 14.84s
TestOutboxWorkerLeaseReleasedAfterProcessKill   PASS 14.25s
package result                                  PASS 42.228s
```

无 MySQL 回归与 race：

```text
internal/platform/applications          PASS 0.813s
internal/platform/applications -race    PASS 2.554s
```

## 边界

- 已证明同一主机、同一隔离 MySQL 容器内的独立进程互斥，以及正常退出和强制
  终止后的锁释放；
- 子进程仍是测试 helper，不是真实 Go G2 worker 进程或生产消息总线；
- 未验证多机网络、TLS、生产 MySQL、生产回执、SLO 或联合 UAT；
- R13 继续保持开发中。

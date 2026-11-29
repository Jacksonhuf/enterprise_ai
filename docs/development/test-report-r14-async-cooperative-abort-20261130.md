# R14 异步任务协作中止闭环（2026-11-30）

## 目的

此前 R14 已验证取消响应、意图持久化和中止信号单元行为，但没有证明一个正在运行的
异步服务任务在收到取消后会实际终止并进入 CANCELED。本轮补该闭环。

## 测试流程

1. 复制仓库数据面到临时目录；
2. 启用 `DE_FG_ASYNC_TASKS=1`、`DE_FG_ASYNC_ABORT=1`；
3. 设置 1500ms 可中止执行窗口；
4. 提交真实 `SERVICE_EXECUTION` 异步任务；
5. 轮询任务至 RUNNING；
6. 通过取消 API 提交 `reason=user_stop`；
7. 校验响应为 `CANCEL_ACCEPTED` 且 `downstream_abort_signaled=true`；
8. 轮询任务终态，必须从 RUNNING 进入 CANCELED。

数据目录为测试副本，任务 ID 和幂等键唯一，不修改仓库运行数据。授权/事件回调仍使用
测试夹具，不冒充生产身份。

## 验证

新增用例：

```text
test_async_service_execution_actually_reaches_canceled   ok
```

相关取消回归：

```text
test_fg_async_abort             3 tests PASS
test_fg_async_cancel_intent     3 tests PASS
test_fg_cancel_idempotent       2 tests PASS
test_fg_cancel_request_contract 7 tests PASS
total                           15 tests PASS in 1.772s
```

## 边界

- 已证明实际执行线程的协作中止和任务终态收敛；
- HTTP 客户端仍为 Starlette TestClient，不是独立网络进程或生产远端服务；
- 授权/事件回调为测试夹具；
- 未覆盖生产多实例原子恢复、真实 G1、跨主机取消、TLS 或联合 UAT；
- R14 继续保持开发中。

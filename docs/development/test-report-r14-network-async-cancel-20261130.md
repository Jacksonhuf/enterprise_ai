# R14 独立网络进程异步取消（2026-11-30）

## 目的

前一轮已证明执行线程可协作中止，但 HTTP 仍使用 TestClient。本轮增加真实 uvicorn
子进程和独立 TCP 请求，验证取消不是同进程测试假象。

## 测试结构

1. 复制仓库数据面到临时目录；
2. 启动独立 ThreadingHTTPServer 作为 F/G 身份与授权 stub；
3. 启动真实 `uvicorn app.fg_api:app` 子进程；
4. 通过 TCP 提交 `SERVICE_EXECUTION` 异步任务；
5. 轮询至 RUNNING；
6. 通过 TCP 取消并校验 `CANCEL_ACCEPTED`、`downstream_abort_signaled=true`；
7. 轮询任务最终状态为 CANCELED；
8. 停止 uvicorn 与 stub 服务。

任务、幂等键和临时数据目录均隔离。

## 验证

```text
test_network_process_async_cancel_reaches_canceled  ok 4.448s
```

完整取消回归：

```text
test_fg_async_abort             4 tests PASS
test_fg_async_cancel_intent     3 tests PASS
test_fg_cancel_idempotent       2 tests PASS
test_fg_cancel_request_contract 7 tests PASS
total                           16 tests PASS in 6.288s
```

## 边界

- 已覆盖真实独立 HTTP 服务进程和网络请求；
- 身份/授权端点仍是本地测试 stub，不是生产 G1；
- 未覆盖跨主机执行、TLS、生产多实例原子恢复、真实网关或联合 UAT；
- R14 继续保持开发中。

# R14远端取消不可达与恢复状态（2026-11-30）

## 问题

完整F/G API测试发现两类取消语义错误：

1. 远端连接不可达时返回`UNREACHABLE`，但清空活动Turn且不返回
   `recovery_required`，页面可能误认为远端已停止；
2. 远端实际返回了2xx但响应体畸形时，被与传输失败混为`UNREACHABLE`，掩盖了
   “已收到未知响应”的状态。

## 实现

- `url.Error`等传输失败映射为`UNREACHABLE`；
- 已收到HTTP响应但无法解析或投影时映射为`UNKNOWN`；
- `ACCEPTED`、`NOT_SUPPORTED`、`UNKNOWN`、`UNREACHABLE`统一保留活动Turn；
- 上述状态返回`recovery_required=true`；
- 只有`CANCELED`、`ALREADY_TERMINAL`可在没有pending/lease时收敛活动Turn；
- 重复停止仍使用同一幂等键和恢复状态；
- 多执行号消息撤权后同时清除`execution_id`和`execution_ids`。

## 测试夹具修正

`TestFGChatProjectsEmptyAndPartialServiceResults`原先由伪D/E返回EMPTY/PARTIAL，却断言
产生usage callback。该伪服务没有发送回调，错误断言使完整API包变红。现将其限定为
终态投影测试；真实usage回调继续由mock-AE集成测试覆盖，没有通过生产代码伪造usage。

## 验证

```text
go test ./internal/platform/api: passed (37.082s)
EMPTY/PARTIAL matrix: passed
remote cancel status matrix: passed
unreachable remote preserves ACTIVE turn: passed
malformed response projects UNKNOWN: passed
repeat stop idempotency: passed
cancel-path -race: passed
```

取消路径定向`-race`已在本机portable Go 1.27.4 + GCC环境通过。

## 边界

- 仍是本机HTTP协议夹具，不是实际远端强制中止；
- 未执行生产MySQL、多实例原子恢复、真实SSE断连或联合UAT；
- R14、R20–R22保持开放。

# R13 事件投递请求ID测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮为AuditEvent/UsageEvent的每次outbox HTTP投递增加安全X-Request-ID。不改变
event_id、Idempotency-Key、严格EventReceipt、重试次数或接收方去重语义。

依据：

- 通用协议要求每个HTTP请求携带X-Request-ID。
- 重试需要新的request_id，但业务调用保持同一Idempotency-Key。
- 请求ID用于追踪，不是身份、授权或事件身份。

## 2. 实现

- `_post_event`每次调用生成`event_`加32位随机hex。
- 原event_id仍作为Idempotency-Key。
- ServiceAuth和Content-Type保持不变。
- Request-ID不持久化到outbox，不跨重试复用。
- 回执校验仍要求原event_id与ACCEPTED/DUPLICATE状态。

## 3. 验证

新增专项，对同一事件连续模拟两次投递，验证：

- 两次X-Request-ID均符合安全格式。
- 两次请求ID不同。
- 两次Idempotency-Key都与原event_id一致。
- 合法EventReceipt仍被接受。

完整非pytest回归：

```text
85个测试文件
328/328通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时33.831秒、32.429秒、33.957秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不证明真实G2/G4或代理会保留该请求头，也不证明跨系统追踪完整。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、生产回执、SLO或联合UAT。
- EventReceipt仍是接收确认，不代表所有下游消费或跨系统exactly-once。

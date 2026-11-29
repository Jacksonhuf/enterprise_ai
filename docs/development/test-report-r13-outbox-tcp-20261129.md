# R13 事件 outbox 真实 TCP 回执测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮用本机真实HTTP接收方验证事件outbox的429重试、DUPLICATE回执和畸形成功回执，
不修改生产接收方或队列schema。

依据：

- R13要求事件ID幂等、有限重试、退避和回执可核对。
- HTTP 200不能代替合法ACCEPTED/DUPLICATE回执。
- 失败不能删除原事件或改变event_id。

## 2. 测试行为

- 第一次真实429失败后事件保持pending，attempts增加且next_at进入退避。
- 将next_at推进到可重试后，使用同一event_id和Idempotency-Key重投并成功清空。
- 请求始终使用当前ServiceAuth，不透传用户委托。
- DUPLICATE回执视为已接收并清空。
- 200无效JSON和event_id不匹配回执均保留pending并增加attempts。
- 连续真实429达到8次后标记EXHAUSTED；后续flush不再访问接收方。
- 同批一个事件429时，其余事件继续投递；只保留失败事件，恢复后仅重试该事件。
- 批次上限为2时，首轮只尝试前2个事件；第3个不增加attempts，下一轮继续。

## 3. 验证

新增6个真实TCP unittest，outbox/回执边界非pytest专项7项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_outbox_tcp tests.test_fg_event_receipt_bounds
```

完整非pytest回归：

```text
73个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 本机HTTP接收方不是生产G2/G4，不证明真实回执持久化、网络切换或多实例消费。
- 未实测8次耗尽后的生产告警、SLO或人工恢复流程。
- 真实MySQL同事务入队和跨实例竞争仍未验收。
- R13/R21继续保持开发中或部分交付。

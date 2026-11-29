# R11/R14 FGX-15/16 正式取消响应测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮收口FGX-15/16取消入口的正式`CancelResponse`成功枚举和`X-Request-ID`差异，
不改变取消目标归属、当前权限、幂等键命名空间、取消意图或协作式中止能力。

依据：

- `contracts/api/fg-ae-v0.3.json`的`CancelResponse`，允许
  `ACCEPTED/CANCELED/ALREADY_TERMINAL/NOT_SUPPORTED`且禁止额外字段。
- `docs/development/fg-ae-contracts.md`规定ACCEPTED只表示请求受理，不代表
  进行中的执行已经终止。
- 所有HTTP请求必须携带1—128位`[A-Za-z0-9_-]`的`X-Request-ID`。

## 2. 实现

- 已完成执行返回`ALREADY_TERMINAL`，不执行也不新增用量。
- 进行中服务在协作中止关闭时返回`ACCEPTED`并保存取消意图。
- 进行中服务在协作中止开启时返回`ACCEPTED`并保存/发送协作信号。
- 响应只保留`cancel_request_id`、`target_id`、`status`和可选`message`；
  不返回`downstream_abort_signaled`等Schema外字段。
- `cancel_request_id`使用完整128位UUID十六进制，不截断随机熵。
- 取消入口认证后、请求体和执行记录处理前强制合法`X-Request-ID`。
- 旧缓存`CANCEL_RECEIVED`/`CANCEL_ACCEPTED`投影为`ACCEPTED`，
  `NO_OP_ALREADY_COMPLETED`投影为`ALREADY_TERMINAL`，旧额外字段不返回。
- 无法映射的旧状态、缺失或非法关联ID返回安全`INTERNAL_ERROR`，不产生
  Schema不合约的成功响应。
- 异步任务管理端点的原有兼容状态不在本切片改变；`CancelRequest`的
  session_id/message_id兼容扩展继续保持OPEN。

## 3. 验证

取消契约专项6项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_cancel_request_contract
```

新增测试覆盖：

- 缺失、含非法字符及129字符请求ID均在取消处理前返回400。
- 已完成与进行中服务的成功响应均通过正式`CancelResponse` Schema。
- 旧兼容缓存和额外字段经投影后仍通过正式Schema。

取消入口、幂等、意图、执行、R19、异步与订单核心相关专项30项通过。

完整非pytest回归：

```text
75个测试文件
284/284通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时32.808秒、32.363秒、33.137秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- `ACCEPTED`不证明远端计算已经停止；真实远端强制中止仍未验收。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go编译/capture、真实MySQL/多实例、联合UAT或生产部署。
- 本地JSON取消缓存仍不证明生产多实例原子幂等或数据库持久化。
- 正式`CancelRequest`只允许reason，当前Go的session_id/message_id兼容扩展
  仍需联合版本化契约收口；R11/R14整体保持开发中。

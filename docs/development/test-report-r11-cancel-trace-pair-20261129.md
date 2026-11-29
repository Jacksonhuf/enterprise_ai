# R11取消兼容追踪字段成对约束专项（2026-11-29）

## 范围与依据

FGX-15/16正式`CancelRequest`只声明`reason`。现行Go stop链路为追踪额外发送
`session_id`和`message_id`，D/E此前作为受控兼容字段接受，但允许只出现其中一个，
随后静默忽略，产生无业务意义的半组请求。

本批只收紧现有兼容边界：

- 正式只含`reason`的请求继续可用。
- 两个兼容追踪字段同时出现、各1—128字符时继续可用。
- 只出现任一字段时返回400 `INVALID_REQUEST`。
- 未知字段、错误类型和超长值仍拒绝。
- 不把这两个兼容字段升级为正式Schema内容，联合版本化冻结仍OPEN。

## 实现

`EXECUTION_REQUEST`侧的`CANCEL_REQUEST` Draft7校验器增加双向依赖：

- `session_id`存在时要求`message_id`。
- `message_id`存在时要求`session_id`。

校验发生在认证之后、执行记录查找和判权之前，因此失败请求不产生取消意图、幂等
缓存或下游中止信号。

## 验证

新增1项unittest，覆盖两个单边字段均被拒绝，并验证在authorization回调前结束。
取消契约及直接执行路径回归：

```text
Ran 11 tests in 0.440s
OK
```

完整非pytest基线：

```text
87个测试模块
342/342通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮墙钟分别为34.704秒、36.579秒、36.781秒；`unittest`报告测试耗时分别为
32.485秒、34.378秒、34.596秒。五项契约/元数据门禁、`compileall`、
`pip check`和`git diff --check`通过；234个改动/未跟踪文件秘密模式扫描0命中。

## 未关闭

- `CancelRequest`追踪字段是否进入正式版本化契约。
- 真实Go stop、远端任务强制中止和真实G1授权。
- 真实MySQL多实例原子取消与联合UAT。

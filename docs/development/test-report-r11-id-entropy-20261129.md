# R11/R14 安全标识熵统一测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮统一D/E随机不透明ID和确定性ID的生成规则。不改变ID在API中的语义、幂等键
命名空间、租户隔离或服务执行ID的确定性算法。

依据：

- ID只用于不可歧义关联，不应以无必要的随机截断降低碰撞余量。
- 幂等和服务执行ID必须可重复且绑定完整可信主体及业务键，不能改成随机值。
- 随机ID长度仍满足正式ID 1—128字符边界。

## 2. 实现

- D3 `new_id`生成完整128位UUID十六进制，用于执行ID与证据ID。
- context receipt ID使用完整128位UUID。
- cancel_request_id使用完整128位UUID。
- validation_id、默认event service_execution_id、E请求ID和开发重放任务ID也使用
  完整128位UUID。
- 异步任务、服务执行和幂等请求继续使用确定性SHA-256命名空间。
- 不缩短或重新解释历史ID；新生成ID与旧ID兼容同一字符串契约。

## 3. 验证

新增D3/默认事件ID专项，并强化context receipt、CancelResponse格式断言：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_id_entropy_contract tests.test_fg_context_receipt_preconditions tests.test_fg_cancel_request_contract tests.test_fg_integrated_orders_core
```

完整非pytest回归：

```text
83个测试文件
325/325通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时33.901秒、31.641秒、33.832秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不进行真实高并发碰撞压力，也不增加跨实例唯一数据库约束。
- 确定性ID是否跨实例唯一仍依赖完整主体、业务键和持久化存储约束。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行真实MySQL/多实例、SLO或联合UAT。

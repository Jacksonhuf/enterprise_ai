# R11 运行时兼容契约冻结报告（2026-12-01）

## 结论

已新增版本化运行 freeze：

- `contracts/api/fg-ae-runtime-compat-v1.json`
- `scripts/validate-fg-contract-freeze.py`
- `ontoexec/contracts/fg_async_tasks_v1.schema.json`

冻结范围为18个正式FGX操作和3个已审核异步任务扩展，共21个操作。
其中16条由D/E Python实现，5条由Go F/G实现。

本次不改变正式v0.3业务Schema，也不把候选兼容冻结冒充正式联合签认。

## 门禁内容

冻结清单记录并以机器门禁校验：

- 正式契约规范化SHA-256；
- operationId、HTTP方法和路径；
- 请求Schema、唯一成功状态、成功响应Schema；
- 默认错误信封Schema；
- `X-Request-ID`和`Idempotency-Key`是否为必填；
- Python/Go实现归属，防止路由串模块；
- 每个操作的本地证据文件；
- 异步任务提交、任务视图和取消响应Schema；
- 异步提交不得接受调用方伪造的owner/tenant身份字段；
- FGX-06兼容Profile OPEN项；
- FGX-18无生产调用方时的capture豁免。

## 验证结果

```text
OK: R11 runtime compatibility freeze
(18 paths, 21 operations, 16 D/E routes, 1 open item)

OK: ExecutionRequest profile drift gate
OK: FGX implementation metadata (13 local routes, 5 non-local operations)
```

专项测试：

```text
python -m pytest -q \
  ontoexec/tests/test_fg_contract_freeze.py \
  ontoexec/tests/test_fg_validation_fixtures.py \
  ontoexec/tests/test_fg_execution_profile_contract.py

28 passed
```

负向测试覆盖契约哈希漂移、正式操作漏登记、Go/Python路由归属错位、
FGX-06 OPEN项被删除、异步任务伪造owner、取消状态漂移和Schema引用越界。

## 仍开放

正式`ExecutionRequest`与D/E兼容Profile在`asset_ref`、`rule_ref`、
`preconditions`和`correlation_context`上的差异仍需联合提供方签认。
该OPEN项不妨碍当前实现继续受机器门禁保护，但R11不能据此登记整项生产验收。

本报告属于本地契约门禁结果，不构成真实A/B/C、真实C2/G1、生产SSO或联合UAT证据。

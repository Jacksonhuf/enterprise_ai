# R11 直接执行 Timeout 最小值对齐报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将直接执行兼容Profile和D1的`timeout_ms`最小值统一到task envelope契约的100，
修改限请求Schema、D1约束、边界测试及开发文档。

依据：

- `contracts/task_envelope.schema.json`的`timeout_ms.minimum=100`。
- D1 `MAX_TIMEOUT=30000`既有上限。
- R11请求Profile必须与执行控制边界一致。

## 2. 修复问题

HTTP兼容Profile与D1此前接受1—99毫秒，低于D envelope契约最小值；同时HTTP在
1—99时会让请求进入授权而不是在入口拒绝。

## 3. 实现

- 直接兼容Profile要求timeout_ms为100—30000之间的真正整数。
- D1底层防御同样拒绝小于100或大于30000的值。
- 超上限继续返回RESOURCE_LIMIT_EXCEEDED；HTTP Profile类型/下界错误返回
  INVALID_REQUEST，均在业务派发前。
- limit/max_rows语义保持不变。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract tests.test_fg_limit_bounds
```

预期覆盖timeout=1、99、0、负数、字符串、布尔及超上限；HTTP错误不调用D。

实际结果：15项通过。当前完整55个非pytest测试文件连续3轮`185/185`通过；
四项契约门禁、`compileall`、`pip check`与`git diff --check`通过。

## 5. 边界与后续

- 本批只对齐直接执行timeout边界，不改变默认5000、超上限30000或实际网络超时。
- Go Runtime/C2双进程、真实执行和容量SLO未验收。
- R11整体继续保持开发中。

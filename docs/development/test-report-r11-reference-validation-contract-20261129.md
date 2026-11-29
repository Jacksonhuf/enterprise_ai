# R11 引用验证请求契约测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐D/E引用验证门面的请求类型与数量边界，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_support.py`、专项测试及开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json` 的 `ReferenceValidationRequest`、
  `PinnedReference` 和冻结响应Schema。
- `docs/development/fg-ae-contracts.md` 的FGX-17。
- 开发台账R11：逐操作核对契约、错误码和未知输入。

## 2. 修复问题

修复前引用验证只判断引用列表和版本非法空，存在以下偏差：

- `references`为字符串时会被逐字符遍历，可能在授权入口产生500。
- 数组内非对象条目、缺失kind/id/version或错误类型未在入口拒绝。
- 引用条目和请求顶层未知字段被静默忽略。
- 引用数量、ID长度、draft_revision类型/长度和用途枚举未按冻结Schema约束。
- 直接调用门面时缺少与HTTP入口相同的请求保护。

## 3. 实现

- 在 `fg_support` 建立 `REFERENCE_VALIDATION_REQUEST` 校验器，与v0.3保持一致。
- HTTP路由在服务认证后校验完整请求，再执行逐项资源授权。
- 直接 `validate_references` 调用同样先校验组装后的请求，防止绕过HTTP层。
- `references`必须为1—100条对象；每条仅允许ASSET/SERVICE、1—128字符
  id/version及可选1—128字符 `contract_revision`；`draft_revision`必填且
  1—128字符；`purpose`固定为 `APPLICATION_RELEASE`；禁止额外字段。
- 非法请求返回HTTP 400 `INVALID_REQUEST`，不进入逐项资源授权。
- 合法请求保持原有VALID、DENIED、VERSION_INCOMPATIBLE、PASS/BLOCKED计算
  和响应结构。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_reference_validation_contract tests.test_fg_internal_routes tests.test_fg_service_execution_contract tests.test_fg_discovery_contract tests.test_fg_r19_http_matrix
```

结果：26项通过。新增3个测试方法覆盖缺失字段、空/非数组/非对象引用、
错误kind/type、超长版本、101项上限、错误用途、未知字段、直接调用前置拒绝及
合法BLOCKED响应。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 直接 `/internal/v1/executions` 已有兼容Profile入口校验，但冻结
  `ExecutionRequest` 与现行Go调用的字段差异仍OPEN：Go直接规则请求可省略
  `preconditions`，并在冻结 `RulePayload` 之外发送 `rule_ref`。
- pytest风格事故注入未执行，当前环境未安装pytest。
- 本机无Go工具链，未执行Go编译、竞态和真实F/G双进程矩阵。
- 本批不改变A/E目录权威、权限判定、引用有效性规则、检查期限或响应结构，
  R11整体保持“开发中”。

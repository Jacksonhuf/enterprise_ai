# R11/R21 FGX-11 运维状态路由测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮实现冻结契约中的FGX-11
`GET /internal/v1/operations/status`，修改限`fg_api`路由、只读状态投影模块、
专项测试与开发说明。

依据：

- `contracts/api/fg-ae-v0.3.json`的`OperationsResponse`及ServiceAuth要求。
- R11逐操作契约覆盖和R21健康/可观测性要求。
- A/B/C在D/E进程内没有独立探针，不得将未探测模块伪报为UP。

## 2. 实现

- 新增服务身份认证路由；该路由不要求用户委托，不调用identity/authorization回调。
- 强制校验`X-Request-ID`；缺失或非法返回400 INVALID_REQUEST。
- 返回`sampled_at`及A—E模块状态；A/B/C固定UNKNOWN并说明D/E未独立探测。
- D/E依赖平台存储：可用为UP，不可用为DOWN；集成模式下业务库不可用使D为DEGRADED。
- `integration_capabilities`按实际证据返回：
  - REFERENCE_VALIDATION取决于服务存储可用性；
  - EXECUTION_CANCEL/SERVICE_EXECUTION_CANCEL取决于取消状态存储可用性，并明确
    只记录意图、不保证远端终止；
  - ATOMIC_IDEMPOTENCY_LOOKUP保持false，因生产多实例原子性未验收；
  - RESOURCE_PROJECTION保持false，因未实现。
- DeError返回固定ErrorEnvelope；普通Exception返回安全500 INTERNAL_ERROR。
- 响应不包含数据库路径、异常文本、令牌或凭据。

## 3. 验证

新增5个unittest：

- 仅服务身份即可访问，且不触发F/G身份回调；
- 响应通过冻结OperationsResponse的Draft 2020-12 Schema与date-time校验；
- 缺失请求ID及错误服务凭据分别400/403；
- DeError与意外异常只返回正式错误字段；
- 平台存储不可用时D/E为DOWN、存储依赖能力关闭；
- 集成业务库不可用时D为DEGRADED、E保持UP。

专项命令：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_operations_status tests.test_fg_de_smoke_health_gate tests.test_fg_health_outbox_unittest tests.test_fg_platform_database_health tests.test_fg_scenario_database_health
```

结果：28项通过。

当前完整非pytest回归：

```text
66个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- FGX-11只提供D/E门面可证明的模块状态，不证明A/B/C真实业务服务、C2/G1或商业模型健康。
- 未执行真实F/G双进程、Go客户端capture、真实MySQL/多实例或部署监控验证。
- 本机无pytest；相关pytest健康矩阵未执行。
- R11/R21整体继续保持开发中或部分交付。

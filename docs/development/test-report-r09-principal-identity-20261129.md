# R09 可信 Principal 类型与执行应用绑定测试报告

日期：2026-11-29（北京时间）

> 后续更新：服务凭据、用途和inactive委托失败已统一为401
> `AUTHENTICATION_REQUIRED`，见
> [test-report-r09-authentication-required-20261129.md](test-report-r09-authentication-required-20261129.md)。

## 1. 范围与依据

本轮强化F/G回调身份结果的principal_context类型和owner隔离边界，修改限
`fg_support.py`、`fg_api.py`、`fg_service_invoke.py`、身份专项测试及开发文档。

依据：

- `PrincipalContext`与`TenantID`契约。
- 执行类接口必须显式绑定application_id和可信应用运行身份。
- 禁止请求体、空配置或演示固定身份提升生产授权。

## 2. 修复问题

此前principal只检查tenant/actor非空。数字、数组或非法租户字符串可能进入
owner_key后被字符串化，产生错误隔离键；直接和服务执行也未统一要求应用身份。

## 3. 实现

- F/G身份introspect结果校验：
  - tenant_id必须为1—20位规范uint64十进制，首位非0且不超过最大值。
  - actor_user_id必须为1—128字符字符串。
  - application_id/application_release_id/turn_id如存在必须为1—128字符。
- 直接执行、同步和异步服务执行额外要求非空application_id；缺失返回
  AUTHORIZATION_DENIED，且不创建任务、执行日志或D/E业务副作用。
- 原则不阻止发现/配置接口省略可选application字段。
- 该验证不使用请求体、环境变量或demo开关提升身份范围。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_principal_identity_contract tests.test_fg_service_execution_contract tests.test_fg_direct_execution_contract tests.test_fg_validation_fixtures tests.test_fg_correlation_binding tests.test_fg_integrated_orders_core
```

结果：36项通过。新增3个principal unittest，覆盖合法身份、数字/空/前导0/非数字/
uint64溢出tenant、错误actor与可选ID，以及执行缺少application_id。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批验证G1返回principal的结构和owner隔离输入，不替代共享SSO/JWT发行方、
  audience、真实租户/组/角色映射、撤销或密钥轮换。
- demo身份仍不是生产身份；R10/R22生产身份与联合UAT未关闭。
- 真实Go/D/E双进程未在本机运行，CI仍须按同一head验证。
- pytest风格事故矩阵未执行；本机无Go工具链。
- R09整体继续保持部分实现。

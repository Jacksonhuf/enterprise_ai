# R09 身份失败401正式分类测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修正Python F/G身份入口把“身份未通过”误报为403的问题，使其与正式协议及Go
现有入口一致。范围包括服务凭据、调用用途、inactive内省和无效委托；不改变已认证
主体缺少执行application绑定、G1授权拒绝或授权回调不可达的既有分类。

依据：

- `docs/development/fg-ae-contracts.md`：身份失效为401
  `AUTHENTICATION_REQUIRED`，无权为403 `AUTHORIZATION_DENIED`。
- Go `mockae`、outbox metrics和平台API对无效服务凭据均返回401。
- ErrorEnvelope只允许`code/message/retryable`。

## 2. 实现

- Python错误目录注册`AUTHENTICATION_REQUIRED`，retryable=false。
- 错误码到HTTP状态显式映射为401。
- 服务凭据错误、缺失/错误X-Invocation-Purpose、inactive内省及无效委托统一返回
  `AUTHENTICATION_REQUIRED`。
- 身份错误发生在资源授权、资产读取、业务派发或D/E副作用前。
- 固定ErrorEnvelope只含`code/message/retryable`，合法请求ID同时写入响应头。
- G1明确DENY仍为403；授权回调不可达/畸形仍走既有fail-closed拒绝。
- 已认证但缺少执行application绑定仍为AUTHORIZATION_DENIED，因为身份已通过但
  执行绑定不满足。

## 3. 验证

新增身份专项：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_authentication_required tests.test_fg_operations_status tests.test_fg_principal_identity_contract tests.test_fg_request_validation_errors
```

覆盖错误服务凭据、缺失用途、错误用途和inactive内省，全部返回401且不调用身份
回调或进入业务；真实本机TCP回调专项同步区分inactive=401与不可达/畸形=403。

身份/边界/真实TCP回调/运维关联19项通过。

完整非pytest回归：

```text
77个测试文件
296/296通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时29.009秒、27.482秒、29.559秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批不接入共享SSO/JWT发行方，也不实现真实撤销或密钥轮换。
- 演示身份不等于生产身份，R10/R22联合身份与UAT仍未关闭。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行Go编译/双进程、真实MySQL/多实例或生产部署。
- R09/R12继续保持部分实现或开发中。

# R12 F/G identity/authorization 真实 TCP 回调测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮用本机真实HTTP服务替代`httpx.post` Mock，验证D/E的FGAuthorization
identity/introspect与authorization/check回调链。

依据：

- R12要求真实A–E权限链，不能只用Mock证明。
- R09/R10生产SSO仍独立，本机回调夹具不代表生产身份。
- F/G不可用、inactive或无效响应必须fail-closed。

## 2. 测试行为

- 真实TCP identity返回可信principal，authorization逐资产ALLOW，资产发现返回数据。
- authorization DENY时逐资产过滤，最终items为空，不泄露无权资产。
- identity active=false时返回403 AUTHORIZATION_DENIED。
- 回调返回无效JSON或503时fail-closed为403，不回显上游错误正文。
- 每个请求都实际访问本机identity与authorization端点。

## 3. 验证

新增3个真实TCP unittest，回调/发现关联专项10项通过：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_callback_tcp tests.test_fg_discovery_contract
```

完整非pytest回归：

```text
70个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- 本机回调夹具不是生产SSO/JWT、共享G1或真实用户组角色。
- 不证明撤销、密钥轮换、跨租户真实提供方、TLS/代理或多实例。
- 真实Go宿主、MySQL和联合UAT仍未验收；本机无pytest。
- R09/R10/R12保持部分实现或开发中。

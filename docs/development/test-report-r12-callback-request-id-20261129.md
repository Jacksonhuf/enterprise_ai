# R12 F/G回调出站请求ID关联测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮为D/E调用F/G identity/introspect与authorization/check增加X-Request-ID。
不改变ServiceAuth、委托签名、身份字段、授权decision或fail-closed语义。

依据：

- 通用协议要求HTTP请求携带X-Request-ID用于关联追踪。
- 同一业务请求的身份、判权和执行应可串联。
- Request-ID不是身份、授权或重放凭据。

## 2. 实现

- FGAuthorization构造回调头时加入当前请求的安全request_id。
- identity/introspect与所有authorization/check复用同一request_id。
- 合法入站ID原样复用；缺失/非法时生成`request_`加32位hex。
- 回调仍使用ServiceAuth Bearer与受保护委托头。
- Go identity/authorization业务字段与decision规则不变。
- 测试夹具隔离认证前的outbox flush，避免真实遗留事件污染观测。

## 3. 验证

新增专项发送一次资产发现请求，捕获identity和多个authorization回调，验证：

- identity回调存在。
- 至少一个authorization回调存在。
- 所有回调X-Request-ID等于当前请求ID。
- 既有inactive、畸形principal、真实TCP允许/拒绝测试继续通过。

认证/真实TCP回调/请求头/资产上下文关联12项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_authentication_required tests.test_fg_callback_tcp tests.test_fg_request_id_response_header tests.test_fg_asset_context_formal
```

完整非pytest回归：

```text
85个测试文件
330/330通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时31.792秒、30.162秒、32.922秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 本批只覆盖本机Mock和真实TCP夹具，不证明生产SSO/G1或代理保留该头。
- TLS、代理、多实例、真实撤销/轮换、SLO和联合UAT仍未验收。
- Request-ID不替代可信principal、ServiceAuth或G1 decision。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。

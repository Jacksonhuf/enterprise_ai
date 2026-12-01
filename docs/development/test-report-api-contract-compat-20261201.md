# D/E 双 API 契约兼容测试报告（2026-12-01）

## 结论

仓库新增 `app.compat_api:app`，一个进程同时暴露：

- 公开业务契约：`/d/v1/*`、`/e/v1/*`、`/g/v1/*`；
- F/G 可信集成契约：`/internal/v1/*`；
- F/G 聚合健康：`/healthz`，组合模式报告
  `mode=fg-de-compat`、`contract_surfaces=[PUBLIC_DE_G_V1, FG_INTERNAL_V1]`。

组合入口不注册公开应用中的 `/mock/*`、`/demo*`、`/dev/*`、`/console` 路由。
`app.fg_api:app` 仍保留为仅 F/G internal 的入口。

## 安全边界

`/internal/v1/*` 继续要求服务 Bearer、`X-Delegation-Token`、
`X-Invocation-Purpose`、`X-Request-ID`，并通过 F/G identity/authorization
回调取得可信主体。测试覆盖缺少服务令牌和在委托失效时 fail-closed，均返回正式
`AUTHENTICATION_REQUIRED` 信封，且失效委托不会进入资产/服务发现。

公开 `/d|e|g/v1/*` 保持其自身契约。公开请求体中的 `principal_context`
不会被转换为 F/G 可信身份；F/G 前端仍只能经 Go BFF 调用 `/internal/v1/*`。

## 通过的验证

| 层级 | 验证 | 结果 |
|------|------|------|
| 本地专项 | `pytest tests/test_compat_api.py`，7 项 | PASS |
| 本地专项 | 兼容、身份、操作状态、健康、validation fixture 联合回归，50 项 | PASS |
| 本地真实代码链 | `/internal/v1/service-executions` 调用真实 E→D→证据规则链，F/G 回调使用受控夹具 | PASS |
| 本地真实 HTTP | 独立 uvicorn 启动 `app.compat_api:app`；health 200、公开 capabilities 200、内部无令牌 401 | PASS |
| 场景回归 | `check_scenario_acceptance.py`：64 + 49 + 34 + 96 项 | PASS |
| 文档/API 门禁 | R02 matrix、R02/R18 doc sync、R18 manifest sync | PASS |
| 契约面 | OpenAPI 38 paths / 39 operations，operationId 无重复 | PASS |

真实 HTTP 结果：

```text
health=200
mode=fg-de-compat
contract_surfaces=PUBLIC_DE_G_V1,FG_INTERNAL_V1
public=/d/v1/capabilities=200
internal_without_token=401
```

## 未纳入本轮通过证据

- Go 双进程 `fg_de_smoke.py` 未完成：本机 PATH 无 `go`，无法构建
  `cognara-dev`；这是工具链阻塞，不是兼容入口结果。
- F/G 身份/授权回调在专项中使用受控 HTTP/测试夹具，不是真实 SSO/JWKS。
- C2/G1 未切换真实组件；远端仍被记录为 `mock`。
- 云服务器部署和 SSH 验收未执行。
- 因此本报告只证明本地专项、Mock/夹具边界和本地真实 HTTP/真实 E→D 代码链，
  不构成生产验收。

## Windows 全量回归说明

`ontoexec` 全量 pytest 中 9 项失败，集中在仅适用于 Unix 的
`SIGKILL`/`signal.pause` 强杀测试，以及 Windows 文件锁清理/子 pytest 超时；
兼容层新增专项及 CPU/路由相关既有回归均通过。该结果必须记录为 Windows
本地平台限制，不能替代 Linux CI 的进程强杀门禁。

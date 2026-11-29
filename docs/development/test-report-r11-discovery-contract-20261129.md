# R11 发现接口请求契约测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐D/E内部资产发现与服务发现的请求入口校验，改动限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_support.py`、专项测试及开发文档。

依据：

- `contracts/api/fg-ae-v0.3.json` 的 `DiscoverAssetsRequest`、
  `DiscoverServicesRequest` 与冻结响应Schema。
- `docs/development/fg-ae-contracts.md` 的FGX-03、FGX-05及目录分页约束。
- 开发台账R11：逐操作核对错误码、分页，并拒绝契约外输入。

## 2. 修复问题

修复前内部发现路由存在以下契约偏差：

- `limit` 通过 `int(...)` 接受字符串和布尔值；值与类型均不符合
  JSON Schema 的 `integer`。
- `cursor` 接受数字等非字符串值，空字符串也未按冻结Schema拒绝。
- `query`、`asset_types` 等字段类型错误时可能产生500，未知字段被静默忽略。
- 服务发现缺少必填 `channel` 时静默使用 `INTERNAL_APPLICATION`，没有要求
  调用方显式声明渠道。

## 3. 实现

- 在 `fg_support` 中建立与v0.3冻结请求Schema一致的
  `DISCOVER_ASSETS_REQUEST` 与 `DISCOVER_SERVICES_REQUEST` 校验器，不修改
  正式OpenAPI契约。
- 两个内部路由先完成服务认证与委托身份解析，再校验请求对象；非法请求在资源
  授权检查和目录筛选前返回HTTP 400 `INVALID_REQUEST`。
- 请求体为必需；空对象仍符合Schema并可返回合法分页结果。
- 资产发现拒绝错误/未知资产类型、超长检索词、空或超长 `domain_ref`、
  非整数/越界分页、错误游标及未知字段。
- 服务发现要求显式 `channel=INTERNAL_APPLICATION`，并拒绝错误查询类型、
  分页类型、未知字段及其他渠道。
- `paginate` 底层只接受真正的整数 `limit`（排除布尔值）与1—2048字符的字符串
  游标，保留1—100分页上限，防止内部直接调用绕过HTTP Schema。
- 合法资产空过滤、资产类型过滤、游标分页和服务分页行为保持不变。

## 4. 验证

专项命令：

```powershell
$env:PYTHONUTF8='1'
python -m unittest -v tests.test_fg_discovery_contract
```

结果：5个测试方法通过，覆盖资产发现14类非法输入、服务发现6类非法输入、
分页底层6类隐式类型/游标错误、缺失请求体以及合法分页回归。

受影响组合：

```powershell
python -W error::ResourceWarning -m unittest -v tests.test_fg_discovery_contract tests.test_fg_internal_routes tests.test_fg_boundary tests.test_fg_callback_unreachable
```

结果：19项通过。

完整非pytest回归：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -q @modules
```

55个测试文件连续3轮均为 `183/183` 通过，三轮退出码均为0。四项R02/R18契约
门禁、Python `compileall`、`pip check` 与 `git diff --check` 均通过。

## 5. 边界与后续

- pytest风格事故注入仍未执行，当前环境未安装pytest。
- 本批使用TestClient与回调夹具，不替代真实F/G双进程、A目录权威和真实数据库
  联调。
- 本批只收紧入口，不改变资产/服务目录数据权威、授权判定、排序或响应Schema。
- R11整体继续保持“开发中”；后续仍需完成HTTP capture扩展、FGX差异冻结及
  真实调用方矩阵。

# F/G—D/E 接入入口（实现中）

异步任务的主体隔离、同键摘要、当前授权和旧记录处理见
[异步任务增量契约](contracts/fg_async_tasks.md)。对应专项纳入 `make check-de` 与CI，
不能以持有task_id代替权限。旧无归属任务拒绝访问，升级前须核对原执行状态。

**工作台 V0.14 增量**　[三组协作入口](../docs/07-optimization/asset-workbench/README.md) · [D/E 与 F 接入任务](../docs/07-optimization/asset-workbench/03_DE执行与F接入_Codex.md) · [后端第 5 节](../modules/ontologymodel/docs/07-optimization/target-design/V0.14_ABCDE后端开发与优化说明.md) · [J11–12 与验收](../modules/ontologymodel/docs/07-optimization/target-design/V0.14_前后端接口与联调验收.md)。本目录承担服务提供侧，Go 客户端和应用编排归根目录 F/G。新增目标不改变本文已有的可信调用约束。

## 独立订单回归（2026-11-23）

`python3 ontoexec/scripts/check_fg_integrated_orders.py` 从版本库中的
`data/upstream_src/create-database.sql` 构建临时 SQLite 数据面，运行
SO1003/SO1002、未知订单、幂等冲突及撤权重放七个用例（含两个用户同键的D子执行缓存隔离）。每次使用新目录和
独立 Python 进程，不读取已有 platform.db，也不改开发者数据。

也可运行 `FG_DE_CHECK_INTEGRATED_ORDERS=1 make check-de`，在既有门禁后追加
该专项；CI 在 D/E 测试步骤中直接执行该专项并传播失败退出码。

无 pytest 环境可运行 `python ontoexec/scripts/fg_integrated_orders_core.py`，
或通过 `tests.test_fg_integrated_orders_core` 子进程回归执行核心九场景：
SO1003/SO1002独立SQL结果与D子执行隔离、未知订单EMPTY、同键重放、换订单409、
缓存重放实时撤权、完成lookup实时撤权、两个用户同键不串用D子执行，以及产能
加班成本NULL/0/超限三态、未知/退役服务版本失败关闭。
该入口同样使用临时目录和仓库SQL，不读取已有platform.db。

测试经过 fg_api → E → D 的真实代码和仓库 SQL，但 C2 是本地 SQLite 适配，
F/G 身份/授权/事件回调为测试夹具。不是 Go 双进程烟测、真实 C2/SSO 或生产验收。
使用已有 `svc.scenario.rush-insert@1.0.0`，不扩大 SO1002 补货服务 v1.1 的订单输入范围。

修复语义：缓存结果返回前仍检查当前 service.invoke；同键不同请求返回
409 IDEMPOTENCY_CONFLICT（retryable=false），不再触发未注册错误码断言。

双契约部署使用 `app.compat_api:app`：同一个进程同时提供远端公开业务路由
`/d|e|g/v1/*` 和 F/G 可信集成路由 `/internal/v1/*`，但不注册 `run.py` /
`app.api:app` 中的 Mock、演示和开发路由。仅验证 F/G internal 契约时仍可直接使用
`app.fg_api:app`；该入口不会暴露公开 A—E 业务路由。

```sh
cd ontoexec
export DE_FG_URL=http://127.0.0.1:8080
export DE_DATA_DIR=/path/to/dedicated-fg-de-data
# 从部署秘密环境注入与 F/G 相同的 COGNARA_SERVICE_TOKEN
python -m app.init_db
python -m uvicorn app.compat_api:app --host 127.0.0.1 --port 8033 --workers 1
```

`app.init_db`是显式本地建表/seed步骤。普通启动只读校验schema，缺失即失败；
`DE_STARTUP_BOOTSTRAP=1`仅保留给隔离测试夹具。生产迁移仍须独立评审和执行。

F/G 使用现有 `--cognitive-url http://127.0.0.1:8033` 参数；该参数会禁止启动 mockae。
F/G 当前宿主仍须 `--demo`，代表本地验证身份，不代表 D/E 使用模拟业务执行。

### 双契约安全边界

| 路由族 | 用途 | 身份与授权 |
|------|------|------------|
| `/internal/v1/*` | F/G 浏览器经 Go BFF 调用 D/E | `COGNARA_SERVICE_TOKEN`、签名 `X-Delegation-Token`、`X-Invocation-Purpose`、实时 identity/authorization 回调；请求体 principal 不作为身份依据 |
| `/d/v1/*`、`/e/v1/*`、`/g/v1/*` | OntoExec 独立公开业务 API | 保持公开 API 自身契约；其 `principal_context` 不转换为 F/G 可信身份 |

两套路由共存只解决部署入口和路径契约，不把公开 API 的身份模型混入 F/G。
F/G 前端只能经 Go BFF 访问 `/internal/v1/*`，不得直接调用公开 A—E 路由。

已实现服务发现、直接规则执行、E 服务调用三条 internal 路由。
每个请求通过 F/G identity/introspect 校验委托，以 authorization/check 实时授权。
调用方提交的 principal 不作为身份依据。D 缓存读取前重新鉴权，直接执行的幂等键绑定企业、用户、应用、发布和轮次，输入变化返回冲突。
FGX-06/07在认证后、请求体/幂等与业务派发前强制`X-Request-ID`；非法值返回
固定`INVALID_REQUEST`，不写入执行日志或触发授权/执行。
`BASIC_METRIC` 不再接收 F/G 签发的 `context_receipt`。D/E 在派发前使用可信委托
独立读取 A4 `EXECUTION_CONTEXT`，并以 D1/D3 结果作为运行证据。
G1 obligations必须能下推到数据层；当前支持ROW_FILTER，未知/畸形/不可下推约束
直接AUTHORIZATION_DENIED，不以skipped降级放行。
FGX-15/16取消成功响应使用正式`ACCEPTED/CANCELED/ALREADY_TERMINAL/NOT_SUPPORTED`
枚举并强制`X-Request-ID`；`ACCEPTED`只表示受理，不代表远端任务已经终止。

本轮仅允许显式输入的 `rule.moq.min_batch`、`rule.capacity.overload`、`rule.atp.can_commit`。
调用实际 D1/D2/D3 和 E 编排，不启动 C2，不导入 A/B/C 数据或 mock roles。
资产元数据 assets.json、E 服务定义与发布、F/G 同名资源授权需要显式准备；入口不自动授予权限或创建合成业务数据。
服务 ID/版本原样使用，不把 replenishment-gap 冒充为 OntoExec 的其他服务。

### 已实现 internal 路由（相对 F/G `cognitive.Client`）

| 路由 | 说明 |
|------|------|
| `POST /internal/v1/references/validate` | 草稿引用版本与 `reference.validate` 授权 |
| `POST /internal/v1/services/discover` | E 服务目录（授权过滤） |
| `POST /internal/v1/executions` | 直接 D 执行 |
| `POST /internal/v1/service-executions` | E 服务调用；返回正式ServiceExecutionResponse并支持同键正式结果重放 |
| `GET /internal/v1/service-executions/{id}` | FGX-09 受权只读服务执行概要与子执行引用 |
| `GET /internal/v1/executions/{id}/evidence` | 证据读取（`evidence_read` 用途） |
| `GET /internal/v1/operations/status` | FGX-11 模块状态与能力开关；仅服务身份，A/B/C无独立探针时为UNKNOWN |

### 能力面开关

| 变量 | 默认 | 行为 |
|------|------|------|
| `DE_FG_DOWNSTREAM` | `rules` | 仅允许三条纯输入 `BASIC_RULE`；不引导 A/B/C |
| `DE_FG_DOWNSTREAM` | `integrated` | 执行 `bootstrap.ensure()`，放开 D 五类能力；`DE_C2_MODE=http` / `DE_G1_MODE=http` 接真实下游 |
| `DE_C2_MODE` / `DE_C2_URL` | `mock` / 未配置 | `http`时必须显式提供HTTP(S) base URL，无本机默认地址 |
| `DE_G1_MODE` / `DE_G1_URL` | `mock` / 未配置 | `http`时必须显式提供HTTP(S) base URL，无本机默认地址 |
| `DE_FG_URL` | 必填 | D/E → F/G 回调基址 |

已具备审计/用量回传、执行lookup、受控取消和异步任务恢复的验证实现；跨重启原子受理与生产多实例恢复仍未完成。
本入口不是全量替代 A—E 网关；未实现路由仍 404，不回退 Mock。

验证：
- `python -m pytest ontoexec/tests/test_fg_boundary.py ontoexec/tests/test_fg_internal_routes.py`
- 双进程烟测：`python3 ontoexec/scripts/fg_de_smoke.py`（需本机可 `go build` cognara-dev）


## 异步队列重启行为（2026-11-24）

启用DE_FG_ASYNC_TASKS时，每个DE_DATA_DIR只允许一个fg_api运行实例（Linux文件锁）。
启动自动核对旧PENDING/RUNNING：可信完成记录的主体、资源、摘要和执行ID完全匹配时
恢复结果；否则标记FAILED且retryable=false，要求核实原执行，不自动重跑或换键。
FAILED不表示远端业务一定失败。原终态保持；轮询和lookup继续按当前授权控制结果访问。
不要以多个uvicorn worker共享此JSON队列；生产多实例需后续持久原子受理方案。
任务文件采用临时文件fsync后原子replace，写入失败保留旧文档，不声称硬件断电完整性。
验证：`python -m pytest -q ontoexec/tests/test_fg_async_restart.py`。

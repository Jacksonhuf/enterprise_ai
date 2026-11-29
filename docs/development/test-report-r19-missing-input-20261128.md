# R19 缺数据与数量边界测试报告

日期：2026-11-28（北京时间）；2026-11-29 补充异步操作类型校验

## 1. 范围与依据

本轮补齐 R19 中可通过现有 D/E `rules` 路径独立验证的输入缺失和数量边界，不修改业务计算、服务版本、接口 Schema 或外部数据源。

依据：

- `docs/development/fg-ae-contracts.md` 直接执行与 `input_schema` 校验要求。
- `docs/development/fg-de-integration-roadmap.md` 的 R19-β。
- 剩余任务台账 R19：缺数据必须显式拒绝，不能由模型推断业务数字。

## 2. 新增覆盖

`ontoexec/tests/test_fg_validation_fixtures.py` 新增：

- `order_id` 存在但 `target_quantity` 缺失：`INVALID_REQUEST`，不能默认为 0。
- `target_quantity` 存在但 `order_id` 缺失：`INVALID_REQUEST`。
- 服务入参 Schema 对缺少订单、缺少数量和空对象分别拒绝。
- 数量边界：1 与 100000 可执行；0 与 100001 拒绝。
- 规则底层拒绝字符串、布尔和浮点数量，不执行 `int(...)` 隐式转换。
- 授权拒绝：`AUTHORIZATION_DENIED`，断言 `E.invoke` 未调用。
- 退役服务：`CAPABILITY_UNAVAILABLE`，断言在业务调用前拒绝。
- 路由级 `POST /internal/v1/service-executions`：授权拒绝返回 HTTP 403；
  退役服务返回 HTTP 503；限流返回 HTTP 429；执行错误返回 HTTP 502；
  F/G 回调超时返回 HTTP 504 `EXECUTION_TIMEOUT`，且业务调用未执行；
  业务调用副作用与错误码均被校验。
- F/G 授权回调响应上限为 64 KiB，超限返回 403 且不进入业务执行。
- 临时 SQLite 上游表包含 `work_centers.overtime_cost_rate=NULL`：
  指标返回 `value=null`，规则返回 `value=null`，均明确报告缺字段，不把 NULL
  当作 0，也不批准成本约束。
- 临时 SQLite 上游表没有目标工作中心行：指标返回“工作中心不存在”且无值；
  规则返回 `value=false` 并给出缺行原因，不批准约束。
- 服务调用返回 `PARTIAL`：保留可用结果及失败原因；同幂等键重放命中完成缓存，
  `E.invoke` 不再次执行。
- E 原生 `CONTINUE_WITH_PARTIAL` 两步执行：一步 SUCCESS、一步 FAILED，
  最终状态为 PARTIAL，保留成功值、失败原因及两步证据引用。
- 服务调用超时 `RESOURCE_LIMIT_EXCEEDED`：执行日志保留不确定认领；同键再次
  请求返回 `VERSION_INCOMPATIBLE` 并要求恢复，禁止盲重放。
- `EXECUTION_TIMEOUT` 的 retryable 属性与 D 门面 HTTP 状态均为一致：true / 504。
- C2 HTTP 适配器超时返回 `EXECUTION_TIMEOUT`，连接失败返回
  `EXECUTION_ERROR`；固定安全摘要不包含私有服务 URL。
- C2 返回 HTTP 504 也映射为 `EXECUTION_TIMEOUT`；G1 不可达固定返回安全 DENY，
  不把异常文本或私有地址带给调用方。
- G1 返回非法 JSON 或非对象 JSON 时同样默认拒绝，不把解析异常升级为执行错误。
- C2 返回非法 JSON 或非对象 JSON 时返回安全 `EXECUTION_ERROR`，保留
  `adapter=c2-http`，不回显响应正文。
- C2 响应体上限为 2 MiB；G1 授权响应上限为 64 KiB，超限分别失败关闭。
- 异步服务提交复用同步幂等键边界，超过 256 字符在写任务前返回
  `INVALID_REQUEST`。
- 取消接口的可选幂等键也复用同一 256 字符边界，在读取执行记录前拒绝超长键。
- 恢复 lookup 公共入口严格要求幂等键 1–256 字符、digest 为
  `sha256:` 加 64 位小写十六进制，async_task_id 分支不再绕过。
- async_task_id 必须为字符串并匹配 `atask_` + 24 位小写 hex；数组等非法类型
  返回 `INVALID_REQUEST`，不再因假值被当作“未提供”。
- 异步服务提交的 `operation` 必须为字符串；省略时使用
  `SERVICE_EXECUTION`，数字等非法类型返回 `INVALID_REQUEST`，不进入授权、
  服务查询、幂等记录或执行队列。
- 同步 service_ref 必须是对象，service_id/version 必须为非空字符串；数组、
  数字等非法类型返回 INVALID_REQUEST 且不调用 E。
- 同步执行门面的直接调用同样先校验 body 为对象、幂等键 1–256 字符，
  再进入授权和服务查询。
- 直接 `/internal/v1/executions` 的兼容Profile校验capability、target/asset_ref、
  payload、preconditions、execution_options与关联字段；歧义双目标、未知字段、
  错误类型和超过256字符的幂等键在授权/D派发前拒绝。
- BASIC_METRIC必须使用与当前主体、目标asset_id及EXECUTION_CONTEXT绑定的未过期
  context_receipt；缺失/未知/过期/目标或级别错误400，主体不匹配403。
- direct/service correlation中的turn_id和application_release_id若与可信委托同名
  字段不一致，在派发前返回403，不能通过请求体伪造关联上下文。
- 直接执行max_rows会规范化为D envelope的limit；max_rows与limit同时出现返回400，
  避免正式行数限制字段被校验后却未生效。
- 直接执行timeout_ms只接受100—30000整数；1/99在HTTP入口拒绝，底层D1同样拒绝
  小于100或大于30000，避免约定最小值失效。
- 直接执行payload按capability校验：Metric必须有parameters，Rule必须有
  `rule.`前缀rule_ref和inputs；Metric parameters限64个标量，dimensions为ID数组，
  filters的property/eq-in/value及未知字段全部校验；Rule inputs同样限64个标量。
  错误在D派发前400。
- 请求JSON递归拒绝NaN/Infinity；嵌套inputs/parameters/引用中的非有限数值返回
  400及安全路径，不进入服务或D派发。
- 原生D任务/校验、E定义/发布/退役/调用及授权Mock写入口同样拒绝非有限JSON，
  不调用handle/define/store。
- JSON嵌套最多64层；超深结构返回400且路径截断到256字符。同步服务门面直接
  调用也拒绝NaN/Infinity，不只依赖HTTP入口。
- F/G缺失、畸形或顶层类型错误请求体不再返回422/Pydantic明细，统一400固定
  INVALID_REQUEST安全信封。
- F/G错误信封包含与X-Request-ID一致的顶层request_id；合法安全值透传，非法值
  生成随机request_id且不回显原输入。
- 原生上游状态只返回固定root标识和数据库文件名，不返回材料目录名或绝对路径。
- E非空SUCCESS输出按不可变output_schema校验；不匹配返回受控502且不回显输出，
  合法SO1002/SO1003订单结果保持成功。
- 服务定义提交时校验input/output JSON Schema本身；非法Schema返回400且不落库。
- 直接执行HTTP矩阵：授权拒绝403且无日志；资源限制429、执行错误502、
  执行超时504；执行期错误保留UNCERTAIN，同键重试409且不再次派发D。
- 无pytest子进程核心链实际执行E/D与仓库SQL：SO1003缺口0、可承诺且
  D子执行与SO1002不相交；SO1002缺口180、不可承诺；未知订单EMPTY；
  同键重放一致、换订单409；撤权后的缓存重放403且无新增usage；完成lookup撤权
  后不返回历史结果；两个用户同键仍保持SO1002/SO1003的D子执行隔离；产能加班
  成本NULL/0/600三态分别未知不批准、0允许、1200拒绝，并恢复临时库原值；
  未知和退役版本均503且不新增usage，活动版本仍可执行。
- 既有未知订单、无缺口、多物料和目标 350 回归继续通过。

## 3. 验证

命令：

```powershell
$env:PYTHONUTF8='1'
python -m unittest -v tests.test_fg_validation_fixtures
```

结果：`test_fg_validation_fixtures.py` 20 个测试方法通过；
`test_fg_r19_http_matrix.py` 11 个路由测试通过。缺失字段测试包含 3 个 Schema
子场景，数量边界包含 2 个非法子场景；`test_fg_http_adapters.py` 10 个适配器
错误协议测试通过。将 `ResourceWarning` 提升为错误后，60 个非 pytest 测试模块
连续 3 轮均为 `198/198` 通过，三次退出码均为 0。

## 4. 进度边界

本轮关闭 R19 的输入缺失和数值边界可重复性缺口。以下仍未完成：

- NULL 列值、缺行、超时和 PARTIAL 合同路径已用隔离 SQLite/服务门面验证；
  真实网络数据源与双进程故障环境仍待。
- D/E service-execution 路由的 403/503 门禁已经用 HTTP 测试验证；真实
  F/G 回调服务、双后端进程和完整权限矩阵仍需执行。
- 真实业务数据验收；SO1002 当前仍是明确标注的合成验证夹具，不能表述为生产数据。

R19 整体继续保持“开发中”。

# R19 独立订单与服务缓存撤权专项

日期：2026-11-23。源码基线 main@dc70193f722e3e719109b5247d10c90f1b7d04a1。

## 问题与结果

- 同一幂等键更换订单后，服务层抛 IDEMPOTENCY_CONFLICT，但 DeError 未注册该码，
  HTTP 请求触发断言，不能按契约返回409。新增FG_CODES兼容扩展，retryable=false；
  旧D/E八类目录与task-result枚举保持不变。
- 服务调用在缓存命中后直接返回，绕过当前 service.invoke 判权。现先验证服务引用并
  判权，再处理缓存/摘要冲突。撤权重复请求返回403，不重算、不新增用量。

上述两个问题均由新增专项先复现失败，再修改代码通过。

## 数据和验收边界

使用版本库 `ontoexec/data/upstream_src/create-database.sql`，临时构建 SQLite；
通过 fg_api → E → D 执行 `svc.scenario.rush-insert@1.0.0`。
不修改 SO1002 专属 replenishment-gap v1.1。

| 用例 | 验收 |
|---|---|
| SO1003 | FG_B200，数量120，可用120，缺口0，最早2026-04-08；五个子执行与证据 |
| SO1002 对照 | FG_A100，数量200，可用20，缺口180，最早2026-04-12；不串订单缓存 |
| SO1999 | EMPTY，result=null，不编造成功结论 |
| 同键重放/换订单 | 原载荷结果一致；换订单409且不可自动重试 |
| 新调用已撤权 | 403，无新增用量 |
| 成功后撤权重放 | 403，不返回旧业务结果，无新增用量 |

F/G身份、授权及事件回调使用HTTP测试夹具，C2为本地SQLite适配。
没有真实商业模型、生产SSO、真实C2/MySQL或Go双进程验收结论。
隔离入口覆盖数据目录和适配器设置，每次启动独立Python进程，结束清理临时库。

## 本地验证

`NO_PROXY=127.0.0.1,localhost make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1`

- 既有D/E门禁40个用例通过。
- R02 D/E矩阵校验通过。
- 新增独立进程专项6个用例通过。
- git diff --check通过。

本机代理环境缺少socksio曾使不可达回调用例在连接建立前失败；安装本机
httpx[socks]并配置本地回环NO_PROXY后完成上述门禁，未改变产品代理配置。
依赖产生pytest/Starlette弃用提示，无测试失败。

CI新增专项步骤；本报告的“通过”只指上述本地结果，远端CI状态另查。

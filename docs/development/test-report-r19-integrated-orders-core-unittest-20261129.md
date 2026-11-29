# R19 无 pytest 真实订单核心链测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

现有七用例集成订单矩阵依赖pytest，本机环境没有pytest且不允许自行安装。本轮新增
不依赖pytest的核心子进程回归，修改限测试脚本、unittest包装、接入说明及开发文档。

依据：

- R19独立订单、真实SQL、模型不编数字和合成数据边界。
- `ontoexec/FG_INTEGRATION.md`的临时数据面和现有七用例说明。
- 当前D/E真实E/D执行、证据与幂等实现。

## 2. 隔离方式

`fg_integrated_orders_core.py`每次创建临时目录，只复制版本库
`data/upstream_src/create-database.sql`，设置独立数据目录后启动新Python进程。
不读取开发者已有`platform.db`，不修改仓库数据。

F/G identity、authorization、audit/usage回调为夹具；E、D、SQL读取、服务执行、
证据和幂等路径运行真实代码。

## 3. 核心断言

- SO1003：状态SUCCESS、缺口0、可承诺、最早2026-04-08、5个子执行、有证据。
- SO1002：状态SUCCESS、缺口180、不可承诺、最早2026-04-12。
- SO1002与SO1003的D子执行ID不相交，证明不串用订单结果。
- SO1999：状态EMPTY、result=null，不生成成功或推断数字。
- 同键SO1003重放返回一致结果。
- 同键改SO1002返回409`IDEMPOTENCY_CONFLICT`。
- 成功结果同键重放在缓存入口仍复核当前service.invoke；撤权返回403，不新增usage。
- 已完成结果lookup有权限时返回原结果；撤权后返回403且不返回service_result。
- 两个不同用户使用同一幂等键分别执行SO1002/SO1003，结果正确且D子执行ID不相交。
- 产能瓶颈服务在`overtime_cost_rate=NULL/0/600`时分别返回未知且不批准、
  成本0且允许、成本1200且拒绝；三次均为4个子执行并带证据，完成后恢复原值。
- 未知版本及已退役版本均返回503 `CAPABILITY_UNAVAILABLE`，不新增usage事件；
  活动版本仍返回成功。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_integrated_orders_core
```

结果：1项子进程集成测试通过，运行约3秒；脚本输出PASS摘要，包含
`completed_lookup_rechecked=true`、`cached_replay_rechecked=true`与
`cross_caller_steps_isolated=true`；加班成本三态计数为3；
`unavailable_versions_fail_closed=2`。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 数据来自仓库合成SQL夹具，不是生产数据。
- F/G身份/授权/事件为夹具，不替代真实SSO、G1、C2或Go双进程联调。
- 该核心子进程回归不替代原pytest七用例，撤权重放、HTTP超时等仍在pytest/CI门禁。
- R19整体继续保持开发中。

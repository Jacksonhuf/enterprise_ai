# R14直接D请求检查点与实际SIGKILL

日期：2026-11-24（北京时间）；基线main@66850aa（PR193）。

## 本批范围

直接D请求复用持久同步日志：调用前RUNNING，完成缓存保存后才清除，异常/非200/缓存
保存失败保留UNCERTAIN，重启后RUNNING转INTERRUPTED。原主体+原幂等键认领与缓存
范围一致，不因换发布/Turn另起执行；内部请求ID不作为D3执行ID或取消目标。
BASIC_METRIC在派发/缓存返回前检查当前asset.context.read。完成缓存写入增加进程内互斥。
本批不实现模型恢复、从D库自动重建完成缓存或外部业务补偿。

## 新增验证

直接日志专项14项参数展开测试：
- 实际handler调用前检查点已存在，正常成功后清除，同键命中缓存不重复执行。
- handler异常、非200及完成缓存写失败，保留未知凭据并阻止同键重派发；日志写失败不调用handler。
- 指标执行/上下文权限在首次及缓存返回前检查；三个归属维度隔离；换发布/Turn仍拒绝原未知键。
- 内部请求ID不能作为cancel执行ID；未知lookup不返回内部原凭据或成功结果。
- 首次缓存读取和认领之间完成的竞态不重复调用；并发同键仅派发一次。
- 16个不同键的服务/直接请求同时保存完成记录，完整保留所有结果。

真实HTTP专项2项：启动独立uvicorn运行实际D handler和规则数据面，身份/授权为独立HTTP夹具。
只在测试子进程包装handler以暂停在进入D前或真实D已成功返回后，没有在生产handler增加故障开关。
发送实际SIGKILL并核对退出信号；同端口/同数据目录重启，检查日志INTERRUPTED、原键409、
lookup UNKNOWN及禁止重放标记。前/后边界平台de_execution数量分别保持0/1，handler不再次进入。
“已完成但F/G缓存未保存”的窗口仍需人工核实，不因底层结果存在而重跑或合成模型结论。

## 测试结果

D/E门禁40 + 123 + 9 = 172项通过，另9个subtests；R02矩阵通过。
完整平台Go竞态通过（COGNARA_REQUIRE_FG_DE_TESTS=1）：

```sh
go test -tags=nomsgpack -p 2 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

runtime 4.188s、API 54.090s、applications 1.653s，其他有测试包均通过。
包含真实D/E、已有Go/D/E SIGKILL、模型日志/lookup与直接执行契约回归。
新增两文件已纳入Makefile check-de及GitHub validation；不是仅在本地临时运行。

## 验收边界

真实规则D数据面已验证；直接指标授权与日志使用受控handler夹具，不代表integrated/C2指标
输入契约已验收。真实SSO、商业模型、MySQL/多实例、模型上下文续推理和业务补偿仍未关项。
JSON运行锁仍限定单运行实例；进程内互斥不等于分布式事务。远端CI须核实同一head。

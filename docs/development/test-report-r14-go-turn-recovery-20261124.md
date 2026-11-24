# R14-1B Go服务轮次恢复第一切片报告

日期：2026-11-24（北京时间）；基线main@f15bc6f9a09f946b26d09bff74d89558c4c0a924（PR188）。

## 交付内容

Go验证服务调用在HTTP发送前保存原Turn、发布、幂等键、摘要及消息关联。
响应丢失时保留ActiveTurnID和待恢复凭据；新聊天继续409，停止接收不清除不确定状态。
会话recover仅按原键查询D/E，不重新调用服务；确认SUCCESS后以ActiveTurnID作CAS，
完成原消息/审计及启用的outbox事务，并清除待恢复凭据。并发恢复只能提交一次。
当前授权、会话所有权、原发布和凭据完整性均校验；凭据不从浏览器会话/列表/改名响应返回。
恢复成功后的继续流仅重放消息，不增加执行或用量。

## PR188审查修复

完成缓存写入中断可能遗留截断JSON，旧启动恢复会抛错并阻止API启动。
新增截断JSON、无效UTF-8、非对象JSON及原子写失败四项回归，修复前全部失败。
启动核对将不可读完成记录视为不可信，使任务FAILED并要求核实，保留损坏文件原字节；
不凭空补完成记录，也不自动重跑。后续完成缓存改临时文件fsync后原子替换，失败保旧。

## 验证记录

完整平台命令（Go 1.26.0）：
`COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost GOGC=30 GOMAXPROCS=2 go test -tags=nomsgpack -p 1 -race -count=1 ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications`

完整回归通过：runtime、api、applications、abc、governance、mockae及迁移命令包。
未提供真实MySQL/PostgreSQL DSN，相应数据库专项跳过；不冒充生产数据库验收。
初轮完整回归发现stop缺少可信应用/发布/轮次导致D/E拒绝，修复后整套重新通过。
stop现在沿可信消息重建委托并用稳定取消幂等键；旧未知取消Go断言同步为404安全拒绝。


| 范围 | 结果 |
|---|---|
| Go applications竞态回归 | 通过；无真实数据库DSN的数据库专项保持跳过 |
| Go API恢复/聊天及真实D/E专项 | 通过；7项新顶层恢复测试含JSON/SQLite、Mock/真实D/E组合及并发回归 |
| 既有D/E门禁 | 40 passed，另9个subtests |
| 异步/恢复/取消/启动安全门 | 92 passed（原88+审查修复4） |
| 独立订单E→D→仓库SQL | 9 passed |
| R02接口矩阵 | 通过 |
| git diff --check | 通过 |

D/E顶层共141项，Go不混入该数。测试不以重复运行累计产品进度。
恢复回归覆盖Mock/真实D/E与JSON/SQLite的组合，在提供方完成后注入响应丢失，
随后关闭并重开存储、重建Go Server，再恢复原结果；断言业务调用仅一次、用量不增加、
成功事件仅一次、消息仅一对。另测未知状态、撤权、跨主体、旧凭据、无效凭据、
并发恢复及stop不释放未知轮次。依赖补齐使用固定上游源码及原go.mod/go.sum，未降级依赖或校验。

## 进度与限制

R14-1A新增损坏完成缓存恢复保护；R14-1B本轮仅服务验证路径。
没有将“存储重开+重建宿主”冒充Go进程硬kill；D/E在集成专项中为实际独立进程。
模型驱动多工具日志、Go硬退出、同步D/E in-flight残留、真实MySQL/多实例恢复与UI恢复入口
仍待后续验收。旧无可信凭据活动轮次继续拒绝，UNKNOWN不允许换键或自动重提。
本轮不声称生产身份、真实模型、全量前端或生产UAT通过；远端CI以真实记录为准。

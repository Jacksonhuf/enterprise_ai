# R20/R21 MySQL后台投递租约清理测试报告

日期：2026-11-27（北京时间）。基线main@9fac9fb6deedf3163999db03aab1e732ea789fd1（PR218）。

## 目标、依据与边界

按剩余执行计划批次3/7/8，修复G后台投递在取消后使用已取消context释放MySQL
会话锁、可能把仍持锁连接返回连接池的问题，同时区分正常竞争和数据库故障。
正式入口为modules/ontologymodel/docs/00_current_project_baseline_index.md；沿
G2/G4（CAP-033/035）运行治理与既有F/G投递契约。输入为租约获取/回调/释放
结果，输出为是否执行及错误；元数据写入权威仍在G，不访问专业模块表。

范围仅backend/platform的既有G持久化租约适配器、worker编排、对应测试及
工程文档。无DDL、新依赖、锁名、配置变量、公开HTTP、认证、事件回执或前端
变更。复用Go F/G工程，不创建Runtime/注册中心，不迁移既有目录；正式Python
主体设计与Go交付工程的既有差异保持OPEN，不反向更改业务架构。

## 行为与验收标准

- GET_LOCK返回0才表示明确占用，不执行flush且返回(false,nil)。连接/查询错误、
  NULL/异常值返回错误；获取响应可能丢失，原连接使用driver.ErrBadConn丢弃，
  避免不确定的持锁会话回池。
- 获锁后在原sql.Conn查询RELEASE_LOCK。使用保留context值但脱离父取消的独立
  5秒context；取消/回调panic仍走defer。结果1才确认释放；其他值/NULL/查询
  错误均丢弃物理连接，并将清理错误与原callback错误合并。panic继续原样传播。
- worker仅把(false,nil)计为mysql_lease_busy；获取故障沿tick错误路径记录，
  不隐藏成正常跳过。flush已提交而清理失败时保留delivered计数和错误；不声称
  投递回滚，也不重新执行业务。内部小函数抽取仅为复用租约编排和验证错误分类，
  不增加公开注入入口或通用Adapter。

5秒是context期限，依赖驱动/底层连接支持，不是进程强制退出SLO。现有worker
完成等待包含租约清理；未增加fencing、锁续期或所有入口的互斥机制。当前静态
锁名/既有手工flush行为不变，不把此修复外推为完整多实例正确性。

## 实际证据

新增6项Store专项及4项worker专项：

| 范围 | 验证内容 | 证据类型 |
|---|---|---|
| 取消后清理 | callback返回取消错误；释放context未取消、有不超过5秒期限、保留追踪值；锁归零，原物理连接可复用 | database/sql与自有SQL驱动夹具 |
| 无法确认释放 | 0/NULL/异常值/查询错误四场景；保留callback错误与释放错误，Idle=0且关闭原连接，下一次租约新建连接 | SQL驱动夹具，不是真实MySQL |
| 获取锁异常 | 明确0占用保留可复用连接；NULL/异常值/查询失败不执行callback，不确定连接丢弃 | SQL驱动夹具 |
| callback panic | 取消后panic保持传播；正常释放或释放失败丢弃两种路径均不残留模拟会话锁 | SQL驱动夹具 |
| 成功callback后释放失败 | ran=true但必须返回清理错误，原连接不可复用 | SQL驱动夹具 |
| 预取消 | 不建立连接、不执行callback，返回取消错误 | SQL驱动夹具 |
| worker分类 | 获取故障不计busy；已知竞争计一次skip；callback取消保留错误 | 内部租约编排函数替身 |
| 已提交计数 | 实际JSON验证flush提交后模拟清理失败，保留delivered=1与错误，重开存储仍DELIVERED | JSON实际持久化；无远端/MySQL验收宣称 |

夹具实现会话锁状态、物理连接关闭计数和database/sql池复用，未接真实MySQL。
旧Store实现对照确定性复现取消遗锁、释放错误隐藏、NULL/异常获取误判与panic
遗锁四组失败（applications0.023秒）；测试后用finally恢复修改版源码。
初次修复专项竞态通过：applications1.043秒、API1.895秒；此后扩展成功callback
释放失败及panic清理失败场景，一并纳入最终完整门禁。

## 完整门禁

Go1.26.0，backend/platform目录，使用既有工具链与离线模块缓存：

```sh
env -u ALL_PROXY -u all_proxy \
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

D/E根目录使用既有依赖，仅过滤Makefile安装依赖的前置命令，所有测试/矩阵与
集成模式配方保持原样，避免本轮安装/升级依赖：

```bash
env -u ALL_PROXY -u all_proxy NO_PROXY=127.0.0.1,localhost \
PYTEST_ADDOPTS='-o addopts= -ra' \
make -f <(sed '/^[[:space:]]*python3 -m pip install -q -r ontoexec\/requirements.txt pytest$/d' Makefile) \
  check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

D/E：198项及9个subtests（12.34秒）+123项（7.48秒）+集成模式9项（0.50秒）
全部通过，共330项及9个subtests，R02矩阵通过。仅既有框架弃用警告。测试局部
移除SOCKS环境变量，项目代理及依赖清单未改。

Go完整门禁全部通过：API120.713秒、applications1.307秒、runtime3.772秒、
开发命令4.358秒，其余平台与迁移命令均通过；含新增全部专项、既有worker
取消/退出、严格回执/对账以及真实Go/D/E和SIGKILL回归。gofmt与git diff --check
通过。最终代码未在完整门禁后继续修改。

## 进度与剩余验收

R20/R21本轮租约清理切片完成，R13/R20/R21整项仍部分交付；R21台账从笼统
“待开发”校准为“部分实现”，没有据此关闭生产验收。一级未关闭仍20项；
R01专项已验收、R04设计完成，R05—R08代码完成但生产验收未关闭。不以PR或
测试数计算产品完成率。专用COGNARA_TEST_MYSQL_DSN未配置，本轮真实MySQL
门控未运行；跨实例竞争/取消、真实身份与模型、正式宿主、停机SLO/备份恢复/
升级回退和联合UAT继续待验收。无新视觉验收。最终head远端CI、自动审查和
合并结果以PR记录为准，本地回归不替代远端CI或生产验收。

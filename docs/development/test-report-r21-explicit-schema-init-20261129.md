# R21 显式数据库初始化测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复普通应用启动自动建库/seed，落实项目总指令中的“数据库初始化与迁移必须
显式执行”要求。

依据：

- `AGENTS.md`要求数据库迁移不得随普通应用启动自动执行。
- R21要求配置与启动行为可解释、失败关闭。
- 本地验证仍需要可重复的显式初始化和seed入口。

## 2. 实现

- 新增`python -m app.init_db`显式初始化命令，建表并调用本地data-plane seed。
- 默认fg_api启动先只读检查平台schema：缺失返回明确错误，不创建文件/表。
- 原生`app.api`启动同样默认只读检查，不自动bootstrap。
- `DE_STARTUP_BOOTSTRAP=1`仅在隔离测试/显式本地场景启用启动bootstrap。
- Makefile新增`init-de`；`dev-de`和`dev-api`先显式运行初始化目标。
- `check-de`只在测试进程中显式设置bootstrap开关，不改变生产默认。
- D/E烟测和R19真实订单核心脚本在启动前显式执行初始化。
- README/FG_INTEGRATION更新首次运行命令。

## 3. 验证

新增5个unittest：

- 默认fg_api缺少schema不创建文件并拒绝启动；
- 显式bootstrap才创建本地schema；
- 原生API默认不创建schema；
- `python -m app.init_db`子进程显式创建成功。
- 已有schema默认启动后数据库字节、assets和seed均不变化。

相关显式启动、store生命周期和数据库健康专项13项通过。

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_explicit_startup_init tests.test_fg_store_lifecycle tests.test_fg_platform_database_health
```

完整非pytest回归：

```text
72个测试文件
279/279通过
连续3轮
ResourceWarning提升为错误
三轮退出码均为0
```

四项R02/R18契约门禁、Python `compileall`、`pip check`与`git diff --check`
全部通过。

## 4. 边界与后续

- `app.init_db`是本地SQLite验证入口，不是生产MySQL迁移工具。
- 真实MySQL schema、备份/回滚、生产变更窗口和DBA签核仍未验收。
- 测试显式开启bootstrap不等于生产允许启动时seed。
- R21继续保持部分交付。

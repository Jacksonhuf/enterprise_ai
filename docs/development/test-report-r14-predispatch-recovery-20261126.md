# R14 首次业务派发前中断恢复测试报告

日期：2026-11-26（北京时间）。基线：main@b922059cc2057affb5cd355b7e3e50de944ee3a3。

## 目标与范围

修复首次业务派发前进程退出导致的永久活动轮次阻断。所属F/G，依据剩余执行计划
R14-1B、F轻量会话运行及G权限/追溯边界。输入仍为严格空对象recover请求；输出新增
ABANDONED_BEFORE_EXECUTION状态。Session由现有F/G Store原子更新，A—E无新增写入。
修改范围限backend/platform/internal/platform/api及docs/development，无前端、依赖清单或DDL变更。

## 实现与验收条件

- 新聊天事务持久生成可识别的v1日志协议租约，业务调用仍先写受租约保护的持久凭据。
- recover事务内复核当前应用权限、所有者、租户、原Turn和期限；仅v1明确格式、到期、
  两类Pending均nil时放弃原轮次，清除活动Turn和租约。
- 旧/未知版本、格式损坏、缺期限、有效租约及任何已有Pending记录不释放不明执行。
- 恢复不请求模型或业务，不自动重放原输入，不记成功消息/业务用量；原键重提标志始终false。
- 旧请求迟到仍被Turn/租约隔离，不能覆盖已经完成的新轮次。

## 自动验证

Go竞态回归命令（backend/platform）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

使用现有Go 1.26.0工具链与持久模块缓存。覆盖九种日志协议边界、共享SQLite双宿主
交错、新请求完成后旧响应拒绝，以及JSON/SQLite独立Go子进程实际SIGKILL、真实D/E
启动、有效租约拒绝、期限推进后恢复。期限推进仅发生在测试持久数据，无生产提前解锁入口。
专项不将模型协议测试提供方视为真实商业模型质量验收。

D/E命令（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

实际结果：D/E 40+123+9=172项、9个subtests通过；R02三项路由矩阵校验通过。
测试框架输出弃用警告，不影响通过结果。
完整Go竞态回归通过（API 106.510秒、runtime 3.959秒，含本批JSON/SQLite SIGKILL与
双宿主新旧请求交错）；其他平台包与两个命令包检查通过。git diff --check通过。
远端CI按最终PR head另行核实并记录在PR说明，不能由本地通过推断远端通过。

## 开发进度与限制

R14新增“可证明首次业务派发前退出”的恢复分支，仍为开发中，不按专项或PR数量计算
产品完成百分比。下一步仍需一般多轮工具恢复、真实MySQL落盘/并发、生产多实例与
时钟/一致版本部署验收。没有专用MySQL DSN，真实MySQL验收保持未完成。

最新main新增A/B/C subtree及根AGENTS，正式设计实际位于modules/ontologymodel/docs。
其Python模块化单体描述与既有用户确认的Go F/G工程存在跨团队基线差异，本次记录并
保留现有实现，不擅自架构迁移；生产统一部署方案仍须协调。本次未改写正式业务设计。

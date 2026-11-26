# R13/R21 本机只读事件排障测试报告

日期：2026-11-26（北京时间）。基线：main@34215855d418a26a3dc00633231bc44190245a6f，PR206。

## 目标与边界

依据剩余执行计划R13“失败可查”和R21运维排障，为已存在的本地D/E队列提供逐记录
元数据查询，不增加重放或自动修复。D/E只读取自己的文件，G事件接收/去重权威不变。
修改限事件模块、本机运维脚本、测试、Makefile和开发/运维文档；无前端、G业务接口、
A/B/C、DDL或依赖变更。不新增公开诊断HTTP路由，操作人须已有本机目录读取权限。
正式设计继承既有索引，不擅自调整跨团队Go/Python架构边界。

## 实现

新增ontoexec/scripts/fg_outbox_inspect.py，默认筛选EXHAUSTED，可选READY、WAITING、ALL。
limit默认50、范围1—200，offset非负。JSON输出同一读取/采样的全局summary、筛选信息、
匹配数量和分页items。每条只输出outbox_id、event_id、kind、attempts、state和
next_at_unix_seconds，不透出原始事件主体、认证头或任意额外字段。旧记录无队列ID
显示null，不迁移、不写盘、不投递。健康汇总与逐项状态共用分类规则。

缺文件表示尚无队列，不创建目录；目录/读取或解析异常不能伪报空队列。CLI读取失败
stdout为空、固定无敏感stderr、退出1；参数越界退出2。成功读取退出0，不等于投递
完成。既有health目录路径错误返回503 UNAVAILABLE，不伪报CLEAR。分页是每次快照，
跨调用之间队列可变化，不承诺稳定游标。

## 测试证据

新增21项Python专项：默认耗尽查询/白名单/无副作用、四种筛选、分页与越界空页、
六种错误参数、实际CLI默认/分页查询、损坏/目录故障、三种CLI参数边界、缺文件及
缺目录不创建。校验队列字节完全不变、旧记录不迁移、认证头/事件内容不输出；
投递/写盘函数被断言从未调用。

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_outbox_inspect.py \
  ontoexec/tests/test_fg_outbox_metrics.py
```

38项通过（21项新增排障、17项健康快照）。独立CLI子进程实际运行入口，不只调用
库函数。Go真实D/E HTTP健康测试扩展目录路径异常，数据变化仅发生在受控测试目录。
这些测试不是生产身份或多实例验收。

完整D/E门禁（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

160+123+9=292项测试及9个subtests通过；R02三项矩阵通过。有既有框架弃用警告。
源码compileall与git diff --check通过。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 105.086秒、runtime 3.794秒，其余平台及命令包通过），包含
真实D/E目录路径故障、业务/严格回执/存储重开及既有SIGKILL恢复。最终head远端CI另行
核实并记录PR，不以本地结果替代远端CI或生产验收。

## 开发进度与限制

R13/R21元数据级只读排障切片完成，两个任务整体仍部分交付。自动恢复、生产告警接线、
真实MySQL同事务/多实例、生产身份和下游消费验收仍待。工具不提供次数重置、删除或
重放入口，不能据此绕过不明执行保护；本地CLEAR不代表所有下游已消费。没有专用
MySQL DSN，不登记真实MySQL验收通过。既有R14、真实模型等开放项不变，不按测试/PR
数量推算产品完成率。

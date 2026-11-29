# R21 平台数据库健康只读探针测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将D/E平台SQLite纳入`/healthz`及D/E烟测，修改限
`ontoexec/app/store.py`、`ontoexec/app/fg_api.py`、烟测、健康测试及开发文档。

依据：

- R21健康/就绪、配置校验与可观测性要求。
- D/E平台库任务、执行、证据、服务和发布数据的本地验证边界。
- `docs/development/fg-ae-contracts.md`的失败关闭原则。

## 2. 修复问题

健康接口此前只检查JSON状态。运行期间平台库被删除、损坏或`de_service`表缺失时，
仍可能返回UP；客户端无法通过健康探针发现主要数据面不可用。

## 3. 实现

- 新增`store.database_status()`：
  - 文件不存在：`UNAVAILABLE`，且不创建空库。
  - 使用`mode=ro`只读URI和有界`SELECT 1 FROM de_service LIMIT 1`探针。
  - 损坏、不可读或必需表缺失：`UNAVAILABLE`。
  - 库和schema可用：`AVAILABLE`。
- `/healthz`新增`platform_database_status`，不可用时返回503 DEGRADED。
- 探针不初始化、修复、迁移或写数据库，不返回路径或SQL原始错误。
- D/E烟测将`platform_database_status=AVAILABLE`纳入启动和全链结束门禁。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_platform_database_health tests.test_fg_health_outbox_unittest tests.test_fg_de_smoke_health_gate tests.test_fg_store_lifecycle
```

结果：21项通过。新增4个数据库探针测试，覆盖：

- 缺失库不创建。
- 初始化库可用。
- 损坏库不可用且原字节不变。
- 缺必需表不可用。

健康接口另测缺失/损坏库返回503，烟测门禁覆盖数据库字段缺失、错误类型及
UNAVAILABLE。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批验证本地SQLite，不替代真实MySQL、多实例连接池、主从/备份恢复和生产SLO。
- `de_service`探针只证明库可读并包含当前必需表，不证明全部业务表数据一致。
- 真实双进程D/E烟测未在本机运行，CI仍须按同一head执行。
- pytest风格矩阵未执行；本机无Go工具链。
- R21整体继续保持部分交付。

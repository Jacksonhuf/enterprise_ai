# R21 Outbox 健康检查失败关闭测试报告

日期：2026-11-29（北京时间）

## 1. 范围

验证 D/E `/healthz` 在本地 event outbox 损坏或不可读时不会伪报健康零计数，
并确保响应不泄露路径、凭据或事件内容。不涉及生产监控接线、备份恢复、
多实例或 SLO。

依据：

- R13 失败可查及 R21 健康/可观测性要求。
- `fg_events` 本地 JSONL 文件为 D/E 投递状态权威。
- `docs/development/fg-ae-contracts.md` 的默认拒绝和输出保护边界。

## 2. 安全行为

- outbox 内容损坏：`/healthz` 返回 HTTP 503，
  `status=DEGRADED`、`outbox_delivery_status=UNAVAILABLE`。
- 响应不包含 `outbox_pending` 等伪造计数。
- 响应不包含损坏文件里的 Authorization、事件内容或本地路径。
- 原始损坏文件保持不变，健康检查不修复、不覆盖、不投递。
- 读取权限错误同样返回 503 且不回显私有目录名。
- `/healthz` 不再返回 `DE_FG_URL` 原值，只返回
  `g1_url_configured=true/false`；未认证响应不泄露回调地址或服务令牌。
- D/E 原生 `/healthz` 同样不再返回 `DE_C2_URL` / `DE_G1_URL`，只暴露
  `c2_url_configured` 与 `g1_url_configured` 布尔状态。

## 3. 测试

新增 `tests/test_fg_health_outbox_unittest.py`，包含：

- `test_corrupt_outbox_is_unavailable_without_private_data`
- `test_queue_io_error_is_unavailable_without_path_disclosure`
- `test_health_does_not_expose_callback_url`
- `test_native_health_does_not_expose_adapter_urls`

四项均通过，并纳入完整 D/E 非 pytest 测试集合。

## 4. 未关闭事项

同日补充开发诊断端点 `/dev/raw` 的行数边界：`limit` 仅允许 1–200。
原实现对负数使用 `min(limit, 200)`，SQLite 会把负 LIMIT 当无限制，存在全表读取
绕过。负数、0 和 201 现在均返回 400 `INVALID_REQUEST`；`DE_DEV` 开关仍保持
默认关闭。回归见 `tests/test_fg_dev_endpoint_limits.py`。

进一步补齐执行与上游诊断入口：

- D1 的 `limit`、`timeout_ms` 必须为正数，负数/0 返回
  `RESOURCE_LIMIT_EXCEEDED`。
- D1 底层直接调用也拒绝字符串和布尔型 limit/timeout，返回 `INVALID_REQUEST`。
- 关系查询和属性图适配器防御性拒绝负 limit，防止 SQLite 将负 LIMIT
  解释为无限制。
- `/upstream/v1/tables/{name}` 的 limit 由 FastAPI 强制限制在 1–200。

新增 `tests/test_fg_limit_bounds.py` 覆盖上述边界。

上游表详情进一步改为双重白名单：

- 表名必须匹配安全 SQL 标识符规则。
- 表名必须真实存在于目标 SQLite `sqlite_master`。
- 使用数据库返回的实际表名构造诊断查询。
- 恶意引号、空格和不存在表均返回 unavailable，不产生 rows。

回归见 `tests/test_fg_upstream_table_safety.py`。
数据库枚举到的特殊表名也统一通过双引号转义，包含 `"` 的表名可安全计数而不会破坏 SQL。
上游状态/构建失败原因不再包含本机绝对材料根路径；成功状态只返回目录名，
不返回完整路径。绝对路径缺失测试已纳入同一回归文件。
底层直接调用也做防御：

- 文档检索 `top_k` 必须为正，超过 20 截断。
- 场景采样 `limit` 必须为正，超过 1000 截断。
- 上游表详情 `limit` 必须为正。

高风险维护端点同日加固：

- `/admin/evidence/purge` 默认返回 403，必须显式设置 `DE_ADMIN=1`。
- `days` 仅允许 0–3650；负数不再把删除阈值推到未来，禁止隐式全量清理。
- 只有保护检查通过后才调用 `d3.purge`。
- 原独立模块验收脚本显式设置 `DE_ADMIN=1`，不影响默认部署。

回归见 `tests/test_fg_admin_endpoint_guard.py`。
服务定义、发布、弃用、退役同时采用同一 `DE_ADMIN=1` 默认拒绝闸门；
默认状态四类写接口均返回 403。

上游 zip 导入也改为有界解包：

- 最多 128 个文件。
- 单文件最多 25 MiB，总解压量最多 100 MiB。
- 拒绝加密文件、空文件名和重复 basename。
- 拒绝 Windows 设备名、控制字符、`<>:"/\|?*`、尾随点/空格。
- 文件 basename 按 casefold 去重，拒绝仅大小写不同但在 Windows 同路径的文件名。
- 合法压缩包可正常解出 SQL/README，输出目录无临时文件残留。
- 已存在同名文件时：内容相同则复用；内容不同则显式冲突失败并保留旧文件。
- 全部校验通过后才写入，每个文件使用临时文件 + fsync + 原子替换。
- 失败时不创建输出目录，也不留下部分 `create-database.sql`。
- 单文件大小、文件总数和总解压量限制均有独立边界测试。

回归见 `tests/test_fg_upstream_unpack_safety.py`。

上游 SQL→SQLite 转换进一步限制列名和主键标识符：

- 只接受安全 SQL 标识符。
- DDL 中统一使用双引号转义。
- `PRIMARY KEY (...)` 右括号后不允许任何非空尾串。
- 恶意列名或主键尾串返回 ValueError，不执行 DDL。

回归见 `tests/test_fg_upstream_sql_safety.py`。

- 生产指标/告警接线、真实日志关联和值班签核。
- 真实 MySQL、多实例、备份还原、升级回滚和 SLO。
- 真实 G 消费与跨系统 exactly-once。

R21 整体继续保持部分交付。

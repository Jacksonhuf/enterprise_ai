# BE-09 G2-DB 与外部入口专项申请

2026-11-23（北京时间）。下列为待批准操作。当前 `BE09_MYSQL_REAL=NOT_RUN`。

## G2-DB 目标和允许操作

候选仅为历史 BE-08 回执记录的本机 TCP `127.0.0.1:3306`、MySQL 8.4.11、UUID `f81673cb-c2d0-11f1-a7b7-2ceafc278d1d`。本次尚未连接。申请先核验当前 UUID、版本、认证主体、角色、会话配置，以及新 schema 和账号均不存在。若不符或有命名冲突即停止。管理连接采用负责人认可的本机遮蔽输入或安全注入。

- 预检限 `SELECT` 实例和会话变量、`CURRENT_USER()`、`CURRENT_ROLE()`、目标对象元数据，及 `SHOW GRANTS`。仅核对拟用空闲名字和已批准的对象，排除密码哈希及凭据列。
- 建立单一隔离 schema `ecp_be09_test`。仅应用下列既有 DDL，共 11 表。按文件核验 SHA-256、查表和约束。无 A4 持久对象。

| 手工 DDL | SHA-256 |
|---|---|
| `scripts/migrations/b1/001_create_b1_semantic_assets.sql` | `776fbbeee7c26dafdda888d677ffceb68d5b8b94865236b23b405a7c57cfaf74` |
| `scripts/migrations/a1_a2_a3/001_create_a123_assets.sql` | `217f995fa4bbc17751a0a7bda5c618f0cfdca6bc8f08da8d1608b53e95da4d86` |
| `scripts/migrations/a6/001_create_a6_lifecycle.sql` | `ab29f995164ba99023d83e1dd457c396d2ba6545dc467d248199d08d5edc37f8` |

| 新账号（均 `@127.0.0.1`，随机口令仅驻进程） | 限定权限 |
|---|---|
| `ecp_be09_migrate` | 11 张目标表的 CREATE，及 DDL 外键父表 `a1_asset`、`a3_asset_responsibility`、`b1_model`、`b1_version`、`b1_entity` 的 REFERENCES。 |
| `ecp_be09_a123` | 本域四张表 SELECT/INSERT，`a2_asset_metadata` 的 `metadata_json, revision` 列 UPDATE。 |
| `ecp_be09_a6` | `a6_asset_lifecycle_event` SELECT/INSERT。 |
| `ecp_be09_b1` | 六张 B1 表 SELECT，`b1_model`、`b1_version`、`b1_member`、`b1_entity`、`b1_review` INSERT。沿用 BE-08 对 B1 锁定读取核验过的最小授予，添加 `b1_model.label` 和 `b1_version.graph_metadata` 两列 UPDATE 授权，用于公开服务执行 `SELECT ... FOR UPDATE`。测试 DML 不更新这两列。 |
| `ecp_be09_readback` | 11 张目标表 SELECT，用于计数及脱敏修订读回。 |

授权 SQL 包括管理员对上述新账号的 CREATE USER、精确 GRANT、核验后 ACCOUNT LOCK；迁移账号仅执行三份 DDL。测试 DML 限公开 B1 导入和审核、A1 注册及 A2 修订、A6 生效/停用等域服务的 SELECT、INSERT、指定列 UPDATE，及验证连接的 UTC/严格 SQL 模式设置。测试夹具为虚构组织，使用最小 TTL 包、合成 Owner、分类和资产角色。实测跨连接稳定资产、分页、停用和重新生效、确切摘要、撤销及双身份拒绝。目录范围和审核策略采用标记为测试用的提供方，A5 普通关联及 BE-08 证据独立验收仍待公开权威入口。事务异常调用 ROLLBACK。DDL 若失败保留已建隔离对象，锁定本专项已成功新建的账号，并记录清单。正常终态也保留合成夹具及锁定账号供复核。删除库、删用户、复用历史库、重开账号各自另批。BE-08 既有对象与账号不在授权范围。

## 缺失公开入口与 G3

- 正式 G1 尚未交付。交付后申请仅在隔离环境装配可信 REST 证据、两个主体的交集发现范围及 B1 审核时证明。候选接点为 `a4_rest.py` 的请求依赖、`a4_model.py` 的范围 Port 与交付方的公开身份/授权合同，届时根据实际文件清单批准。默认路由继续关闭。验证撤销、无权与不存在响应一致、直接与委托身份、范围和治理差异，回退为移除正式装配。
- A123 当前可按公开 ID 清单安全读取。如果 G1 只能提供受权范围表达式，后续最小变更限定 `domains/a_assets/a123_service.py`、`a123_mysql.py` 及其公开契约和专项测试，先约束范围再做存储页读取。正式范围表示待交付。候选新增签名与查询须在实际范围合同确认后复核。
- A5 只交付 Mapping。普通关联待 A5 权威模块先确认持有的关系数据及 `a5_service.py` 公开有界读取签名。BE-08 提供了证明查询，但缺安全只读依赖和证据可见性来源。候选接点为 `be08_integration.py` 与 BE-08 契约，依赖 BE-10 可信配置交付及受权证据读取。分别验证只读、越权与撤销、精确版本绑定、失败裁剪，回退为卸载各提供方。当前无跨域代码或真组件执行申请。

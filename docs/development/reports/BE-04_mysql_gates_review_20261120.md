# BE-04 MySQL 变更审批草案

2026-11-20（北京时间）。G-DB 与 G-MYSQL-LOAD 已获用户批准。下列为审批时范围及现场计划。执行时用户另明确同意使用现有管理账号进行离线操作。执行证据见 [BE-04 验收报告](BE-04_execution_report_20261120.md)。

## G-DB · C1 元数据与隔离集成验证

现场确认的 BE-03 元数据库仅为 B1 隔离库 ecp_b1_be03_test。应用当前配置指向业务事实源。项目正式平台元数据库尚无可核实的独立实例库。建议先用专属隔离库验证 C1 写入与重读，正式元数据库选址作为独立决策。

| 项目 | 待批准范围 |
|---|---|
| 实例与隔离库 | MySQL 127.0.0.1:3306。新建 ecp_c1_be04_test，默认 utf8mb4/utf8mb4_0900_ai_ci，遇已有同名库先核验归属与结构。 |
| DDL | 显式应用 [001_create_c1_metadata.sql](../../../scripts/migrations/c1/001_create_c1_metadata.sql)，仅建 c1_source、c1_resource、c1_resource_origin。含独立主键、MySQL 关联完整性、资源类型检查、关联版本及 JSON 对象。 |
| 执行账号 | DDL 账号独立管理，仅可创建隔离库和三张表所需 CREATE/REFERENCES。数据访问账号仅对本库三表授权 SELECT、对 source/resource 最小 INSERT、UPDATE，对 origin 授予 INSERT、DELETE 用于关联替换。优先使用已存在的受控账号，创建或授权新账号须纳入明确批准范围。 |
| 实际测试写入 | 单次测试保留本批独立前缀的合成记录，三个源、七个资源与来源关系。验证跨连接读回、按授权结果集、重复冲突、版本冲突和来源替换，目标受控到隔离库。 |
| 影响与回退 | DDL 有隐式提交，执行前留证库、表及约束。失败核对已创建项与应用日志，运行失败的 InnoDB 数据事务可回滚。删除短期隔离库、部分表或留存测试数据另行审批，依赖顺序为 c1_resource_origin、c1_resource、c1_source。 |

测试在可信本地进程注入独立连接配置。C1_MYSQL_HOST=127.0.0.1、C1_MYSQL_PORT=3306、C1_MYSQL_SCHEMA=ecp_c1_be04_test、C1_MYSQL_L2=1，并通过安全环境注入 C1_MYSQL_USER、C1_MYSQL_PASSWORD。

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider backend/tests/integration/test_c1_mysql.py
~~~

## G-MYSQL-LOAD · 7 表业务数据离线复制

源库 ontology_demo_database；目标库 cognitive_platform_data；同实例 127.0.0.1:3306。S0 库枚举与目标表查询均未发现目标库。DDL 前再次核验。复制范围是下表 7 张表在已批准的一致性快照中的全部行、全部已列映射字段。atp_commitments 含方案成本及 JSON 解释和快照，按现有业务数据权限管理，批次证据仅记录摘要。

| 固定表 | 现场源行数 | 现场列数 | 目标主键 | 目标现场状态 |
|---|---:|---:|---|---|
| inventory | 9 | 11 | inventory_id | 目标库未发现 |
| inventory_inbound | 2 | 7 | inbound_id | 目标库未发现 |
| purchase_orders | 2 | 6 | po_id | 目标库未发现 |
| work_center_calendar | 70 | 6 | calendar_id | 目标库未发现 |
| work_center_shifts | 0 | 6 | shift_id | 目标库未发现 |
| work_center_maintenance_schedule | 0 | 7 | maintenance_id | 目标库未发现 |
| atp_commitments | 2 | 16 | commitment_id | 目标库未发现 |

- [逐表列映射](../../../scripts/data_prep/be04/mysql_mapping.json) 为同名、同序、无业务值转换。[目标 DDL](../../../scripts/data_prep/be04/mysql_target_schema.sql) 保留 InnoDB、类型、空值、默认、排序规则和原生表列注释。目标增加七个主键。源库现场无这些物理主键，候选键已经按初检和 dry-run 验证实际唯一。源表及其权限保持只读。
- 目标账号按操作分离。来源读取账号使用已有的 7 表 SELECT 权限。迁移账号负责目标建库建表并确认无触发器。目标加载账号仅用 SELECT/INSERT，独立验证账号用 SELECT。涉及账号创建、授权或范围变化须随获批操作明确。
- 遇已存目标库，先校验完整表清单、结构、已有触发器和数据。7 表均为空才允许首次加载。7 表全量精确相同则复跑只核对。其他状态停止并报告，不做补齐覆盖。
- 复制使用只读源快照、同实例独立连接、目标互斥锁、全范围锁定读、每批最多 250 行及 7 表共同事务。提交前校验数量、键和全列摘要。连接或语句失败可回滚未提交数据，提交状态不确定先执行独立只读校验。目标建库建表 DDL 隐式提交，任何后续结构或数据回退另行审批。
- 建表后依次执行 dry-run 比对、首次显式复制、独立只读验证、同范围复跑及再次验证。实际命令见 [脚本说明](../../../scripts/data_prep/be04/README.md)。现场源端 dry-run 运行 ID 3bcdb5ec-3c64-465a-a7b4-d84a35dda1cc，退出 0，7 表 85 行，目标状态 target_not_checked。

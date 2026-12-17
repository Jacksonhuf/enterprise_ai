# T04-ENV-01B MySQL 双库结构与七表数据一致性验证报告

## 实例和数据边界

`PASS_READ_ONLY_ENV`。MySQL 客户端复用既有、已认证的本机管理员会话。实测主机 `LAPTOP-735T8TIO`、MySQL 8.4.11、3306，服务 UUID 与附件给定值匹配（SHA-256 前 12 位 `6b9d0cbbf615`），数据目录匹配 `C:/ProgramData/MySQL/MySQL Server 8.4/Data`。Windows `MySQL84` 为 Running，服务 PID 5844，监听进程 PID 8016。两者均为 `mysqld.exe`，后者的父 PID 为 5844。CIM 进程映像路径为空。服务启动账户为 `NT AUTHORITY\NetworkService`。

`ontology_demo_database` 有 25 张基表和 0 张视图，是原始 ERP 模拟业务源。`cognitive_platform_data` 有 7 张基表和 0 张视图，是选择性离线 ETL 形成的关系型事实层。当前附件所述两库与实查相符。后续关系事实访问目标为 `F → D → C2 → Ontop → cognitive_platform_data`。本轮 SQL 是授权范围内的离线核验。来源如下。[现场基线](<MySQL 现状、数据结构与场景缺口记录.md>)、[BE-04 MySQL 审批范围](../../development/reports/BE-04_mysql_gates_review_20261120.md)、[目标架构](../target-design/target-design-index.md)。

## 七表结构和内容

用仓库 `be04-mysql-v1` 的固定列顺序和业务键生成只读查询。按键的二进制顺序计算各键和各整行 JSON 的 SHA-256，再对排序后的固定长度摘要聚合求 SHA-256。列定义摘要涵盖列顺序、名称、类型、空值约束、默认值、额外属性、字符集、排序规则、注释和生成表达式。另查主键与目标触发器。摘要均以较短前缀展示，比较使用完整值。原表未见主键，目标七张表各有对应业务键主键。目标触发器数为 0。

| 表 | 源 / 目标行数 | 映射列数及列定义 | 业务键 / 目标主键 | 键摘要前 12 位 | 行摘要前 12 位 |
| --- | ---: | --- | --- | --- | --- |
| `inventory` | 9 / 9 | 11 / 11 一致 | `inventory_id` | `9246a7b97242` | `b76306042611` |
| `inventory_inbound` | 2 / 2 | 7 / 7 一致 | `inbound_id` | `bd2b583a78c9` | `8ea773d8a88f` |
| `purchase_orders` | 2 / 2 | 6 / 6 一致 | `po_id` | `b29f43e31d35` | `1b9446d91a74` |
| `work_center_calendar` | 70 / 70 | 6 / 6 一致 | `calendar_id` | `173e1d23e65a` | `6ff23a47a1b9` |
| `work_center_shifts` | 0 / 0 | 6 / 6 一致 | `shift_id` | `e3b0c44298fc` | `e3b0c44298fc` |
| `work_center_maintenance_schedule` | 0 / 0 | 7 / 7 一致 | `maintenance_id` | `e3b0c44298fc` | `e3b0c44298fc` |
| `atp_commitments` | 2 / 2 | 16 / 16 一致 | `commitment_id` | `9d80e6fcfda3` | `b8cd7df83bdf` |

七张表的不同业务键数均等于各自行数，未发现空白或首尾空格键。两张空表是已确认的空集。第一条查询发现日历的摘要拼接超出默认阈值，第二条查询仅对该语句使用 `SET_VAR(group_concat_max_len=8192)` 优化器提示，两侧取到应有的 4480 字节，键和全行摘要一致。首条查询和复查均为只读 SELECT。目标表的主键是预期结构差异。上述实测范围为 `PASS_DATA_VERIFICATION`（独立 SQL），原仓库脚本逐侧 `SHOW CREATE TABLE` 原文哈希与 Python 编码摘要仍为 `NOT_RUN`，本轮没有把辅助摘要等同于脚本输出。来源如下。[七表映射及逐侧预期 DDL 哈希](../../../scripts/data_prep/be04/mysql_mapping.json)、[实际查询与执行记录](../06-execution-records/T04-ENV-01B_MySQL-Neo4j现有环境验证执行报告.md)。

## 最小权限账号与配置

| 身份或检查 | 当前权限元数据 | 验证与结论 |
| --- | --- | --- |
| `be05_ontop_b_ro@127.0.0.1` | 平台 7/7 表级 SELECT。无库级 SELECT、额外表/写授权、角色或代理授予，未检出全局实权，未锁定或过期。实例无必选角色 | 保留现有账号。脚本可用的安全凭据引用未取得，实际身份登录、会话有效授权与七表实际读取 `BLOCKED_MYSQL_TARGET_CREDENTIAL` |
| `be04_data_read`、`opt04a_facts_reader` | 回环，各覆盖平台 7/7，未检出额外授权。另有目标写账号，其权限与本任务不匹配 | 保持原用途，未切换身份 |
| 原始库 `be05_ontop_a_ro` | 现有来源候选只有部分原始表 SELECT，七表 ETL 和十四表投影清单的整表授权命中分别为 0/7、0/14 | 范围不适合本轮。此次筛查未找到合格原始库身份，`BLOCKED_MYSQL_SOURCE_READER` |
| 管理员 | 当前客户端会话已成功认证并完成 SELECT 元数据和内容汇总 | 管理会话只用于本次核验。没有脚本可安全使用的管理员连接引用，也没有在会回显或保留新密码的客户端查询窗口创建账号 |

若通过本机安全管理员连接补齐来源账号，七表校验优先使用独立回环身份，只授予 `mysql_mapping.json` 中七张原始表的 SELECT。图专项在真实 C1 ID 和图只读账号就绪时，再复核十四张表所需的独立源读权限。保留现有平台库账号，数据和运行元数据使用各自身份。没有创建数据库、创建账号或修改授权。

现有工具支持 `BE04_MYSQL_HOST`、`BE04_MYSQL_PORT`、`BE04_MYSQL_SOURCE_USER`、`BE04_MYSQL_SOURCE_PASSWORD`、`BE04_MYSQL_TARGET_READ_USER`、`BE04_MYSQL_TARGET_READ_PASSWORD`，图读源用 `BE04_MYSQL_GRAPH_SOURCE_USER`、`BE04_MYSQL_GRAPH_SOURCE_PASSWORD`。主机和端口使用当前本机设置，库名由工具按角色固定。`modules/ontologymodel/.env` 未发现、未跟踪并命中 Git 忽略规则，保留为现有支持的本地秘密文件位置。脚本目录下 `mysql.env`、`neo4j.env` 未命中现有忽略规则，未在其中保存设置。来源如下。[连接模板](../../../scripts/data_prep/be04/mysql.env.example)、[角色选择和本机边界](../../../scripts/data_prep/be04/mysql_plan.py)、[BE-05 历史目标账号](../../development/reports/BE-05_s3_ontop_component_result_20261121.md)。

## 正式脚本门禁

`verify_mysql` 和 `mysql_copy --dry-run` 已完成源码和工件哈希核对。前者对源、目标使用独立只读事务并核对 DDL、计数、逐键及逐行摘要。后者只有 `--execute` 才选择写账户、取锁、复制和提交，dry-run 在有目标读身份时只读对比。两者正式执行受源、目标账号门禁阻塞，状态 `NOT_RUN`，未产生正式执行退出码。补齐独立账号后可直接按执行报告命令重跑。现有七表保持现状。来源如下。[独立验证入口](../../../scripts/data_prep/be04/verify_mysql.py)、[复制入口与 dry-run 分支](../../../scripts/data_prep/be04/mysql_copy.py)。

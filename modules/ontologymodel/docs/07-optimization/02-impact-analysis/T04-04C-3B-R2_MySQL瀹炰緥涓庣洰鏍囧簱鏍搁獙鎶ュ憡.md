# T04-04C-3B-R2 MySQL 实例与目标库核验报告

- 核验日期 2026-12-10，Windows 本地回环。
- 实例归属为 `BLOCKED_DB_OWNERSHIP`。认证连接与本机登记的 `MySQL84` 高度一致，监听 PID 和实例是否为项目专用仍待证明。
- `DB_REUSED` 仅指对现有两个 schema 的实库只读盘点。Ontop 读取身份和项目运行时复用仍待验证。

## 实例证据

| 证据 | 实际结果 |
| --- | --- |
| 客户端配置参考 | 用户截图为 `127.0.0.1:3306`、`root`，数据库字段留空。盘点复用客户端里已认证的连接，在对应 schema 的查询窗口执行 SELECT，未读取遮蔽凭据 |
| Windows 服务登记 | `MySQL84`，启动类型自动，服务账户 `NT AUTHORITY\NetworkService`，映像 `C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqld.exe`，配置 `C:\ProgramData\MySQL\MySQL Server 8.4\my.ini`，二进制产品版本 8.4.11.0 |
| 登记配置 | `port=3306`、`mysqlx_port=33060`、`server-id=1`，数据目录规范化后为 `C:/ProgramData/MySQL/MySQL Server 8.4/Data`。所检配置片段未发现有效 `bind-address`。实际 IPv4/IPv6 回环均可达，其他绑定接口未知 |
| TCP 和协议 | 3306、33060 在两个回环地址均 TCP 可达。IPv4 3306 的 MySQL 握手版本 8.4.11 |
| SQL 认证交叉证据 | 运行版本 8.4.11、端口 3306、服务 UUID 的 SHA-256 前 12 位 `6b9d0cbbf615`、`@@datadir` 与 Windows 配置匹配。SQL 会话为配置中的管理员，会话当前角色 `NONE` |
| 进程与隔离 | `sc.exe queryex` 和 owner-PID API 均拒绝访问，CIM 未提供所需结果，`netstat` 未返回可归属 PID。Docker 本地引擎管道不可用，WSL 枚举被拒绝。现有多个逻辑库表明同实例承载多套本地可见资料。需所有者确认使用边界。无证据将实例判为共享、远程、预生产或生产 |

## 现存数据库与复用结论

| 实际 schema | 基表 / 视图 | 用途及判断 |
| --- | ---: | --- |
| `ontology_demo_database` | 25 / 0 | 与样板的 25 张表规模及 BE-04 来源库命名吻合，抽样核实库存、在途、订单和 ATP 表。推荐作为原演示数据来源候选。归属、正式 A5 源绑定和 Ontop 复用需分别确认 |
| `cognitive_platform_data` | 7 / 0 | BE-04 留存报告记录为 C1 受控业务数据切片，实时库表及样本计数吻合。优先作为后续 Ontop 接入复核候选，原因是范围较小、库存与在途已有主键。仍须验证目标事实覆盖、来源承诺与实际只读权限 |
| `abc_issue_fix_c2_facts` / `ecp_abcval_facts` / `ecp_be10_facts` | 3 / 0、3 / 0、1 / 0 | 本轮仅确认存在及规模。保持各自现有用途，无生产绑定判断 |

| 样本对象 | 原演示库 | C1 切片 | 实际时间字段 |
| --- | --- | --- | --- |
| `inventory` | 9 行，9 个不同 `inventory_id`，无主键及索引 | 9 行，9 个不同 `inventory_id`，主键且唯一观测索引为 `inventory_id` | `last_updated` |
| `inventory_inbound` | 2 行，2 个不同 `inbound_id`，无主键及索引 | 2 行，2 个不同 `inbound_id`，主键且唯一观测索引为 `inbound_id` | `expected_arrival_date` |
| `customer_orders` | 4 行，无主键及索引 | 本表未作切片复用判断 | `requested_date`、`committed_date` |
| `atp_commitments` | 存在，无主键及索引 | 主键且唯一观测索引为 `commitment_id` | `committed_date`、`capacity_snapshot`、`inventory_snapshot`、`actual_delivery_date` |

两库库存表均返回 `item_id`、`plant_id`、`storage_location`、`reserved_qty` 和 `last_updated`。在途表在本次选定字段中只匹配 `item_id` 和 `expected_arrival_date`。两库的库存、在途均未找到离线 A06 的 `DEMO-T04-MATERIAL`。两库表名中匹配 reservation/snapshot/observation/coverage/manifest 的对象为 0。业务列的 ATP 快照名称、当前行数和单表主键无法证明跨集合同一观察、完整贡献范围和授权覆盖。现有数据可盘点，A06 真实结果、本地正式来源、当前 A5 绑定和 Ontop 真实访问均未验收。来源如下。[BE-04 MySQL 核验](../../development/reports/BE-04_mysql_gates_review_20261120.md)、[A06 固定样例](../../../scripts/seeds/data/t04_supply_scenarios_v1.json)、[A5/C1/C2 贡献范围候选契约](T04-04C_A5-C1-C2贡献范围与事实完整性候选契约.md)。

## 账号与实际权限

管理员会话同时验证了实际认证和已授予的特权。直接权限包含本次检查的 8 类全局写入或管理权限，`IS_GRANTABLE=YES` 的全局权限条目为 70，实例无配置必选角色。R1 的本机管理员身份缺口对本次客户端盘点已解除。

| 目标 | 有直接 SELECT 的主体 | 满足本次收紧筛选的主体 | 真实身份验证 |
| --- | ---: | ---: | --- |
| `ontology_demo_database` | 1 | 1 | `NOT_RUN` |
| `cognitive_platform_data` | 4 | 3 | `NOT_RUN` |

元数据检查覆盖 schema/表/列授权、账号锁定和过期标志、全局静态和动态授权、角色边、代理授权及授予选项。收紧筛选排除目标库以外直接授权以及目标库内非 SELECT 授权，排除全局非 USAGE、可转授、动态权限、角色赋予及代理授权。仅经角色授权的主体不进入直接候选计数。

| schema | 候选用户名 | 主机范围 | 库级 SELECT | 库存 / 在途整表 SELECT |
| --- | --- | --- | --- | --- |
| `cognitive_platform_data` | `be05_ontop_b_ro` | 回环 | 无 | 有 / 有 |
| `cognitive_platform_data` | `be04_data_read` | 回环 | 无 | 有 / 有 |
| `cognitive_platform_data` | `opt04a_facts_reader` | 回环 | 无 | 有 / 有 |
| `ontology_demo_database` | `be05_ontop_a_ro` | 回环 | 无 | 无 / 无 |

历史 BE-05 将 `be05_ontop_b_ro` 用于 C1 切片的 Ontop 专用读取。本轮权限元数据显示它仍覆盖库存及在途，建议优先验证复用。原演示库候选不具备这两张表的整表权限。还需用候选身份真实登录，核实 `CURRENT_USER()`、`CURRENT_ROLE()`、`SHOW GRANTS FOR CURRENT_USER()`、正式对象白名单、Ontop 出站来源和受控查询，状态 `BLOCKED_PERMISSION`。本次没有可用的候选账号秘密引用。来源如下。[BE-05 历史组件核验](../../development/reports/BE-05_s3_ontop_component_result_20261121.md#L7)。

先按既有身份复用路径核验。业务事实由 Ontop 使用仅够读取已批准对象的 SELECT 身份。C2 运行槽、回执与审计继续走各自受控身份。应用配置现有变量为 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`。模块 `.env` 和 `.env.local` 命中忽略规则且未跟踪，未找到对应本地文件。交接可通过获准的既有本地连接或安全秘密引用复用账号，当前保存配置为参考端点与 schema 候选。来源如下。[配置加载](../../../backend/src/cognitive_platform/config.py)、[环境阻塞和验证条件](T04-04C-3B-R2_环境阻塞与用户确认事项.md)。

## 创建判断

两套候选均已存在，且有静态只读候选。数据库和账号创建均为 `NOT_RUN`。样板经静态检查包含 1 条 CREATE DATABASE、25 条 CREATE TABLE、21 条 INSERT INTO，表创建未带 IF NOT EXISTS。未发现 ALTER/UPDATE/DELETE/DROP/TRUNCATE/REPLACE/USE/CREATE USER/GRANT。样板按 LF 规范化后的 SHA-256 为 `394a6b355e6dbe6e25cbb17e4863259f7beff598b5d041cbe695d8403eacd1d0`，与 HEAD 一致。现有库上重放会遇到建表冲突，且种子仍有写入路径。来源如下。[MySQL 样板](../../../scripts/data_setup/mysql/create-database.sql)。

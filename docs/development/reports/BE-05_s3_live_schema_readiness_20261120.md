# BE-05｜S3 只读结构与正式登记就绪检查

2026-11-20 23:55:24（北京时间），MySQL 8.4.11，`127.0.0.1:3306`。本次经授权仅查看配置和结构；没有查询业务行（含行数和键值）、执行数据库写入或修改授权，也未登记 C1、写 A5、启动 Ontop 或改动 TTL。

## 已具备

- **实际结构采集 PASSED。** 在本地窗口隐藏输入现有账号凭据，使用 `START TRANSACTION READ ONLY` 和 `ROLLBACK`。查询只涉及连接版本/端口/大小写模式与限定的 `INFORMATION_SCHEMA.TABLES/COLUMNS/STATISTICS`；没有直查业务表或 B1/C1/A5 记录。采集和离线对照退出码均为 `0`。该账号只证明元数据可见性，未将它当作正式服务账号或 G1 登记身份。
- **11 张表、107 列均匹配仓库 DDL 的列名、SQL 类型和可空性。** A 组以种子 DDL 为对照，B 组以 BE-04 目标 DDL 为对照；均为 InnoDB。索引实测见下表。原始快照含表定位、排序规则、逐列类型/空值和索引属性；未采集表/列注释、业务行或凭据。
- **B1 原件已核对。** TTL 1.1.0 的 SHA-256 仍为 `e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`；这只能证明本地原件，不证明登记包可授权读取。S2 A5 核心验收不变。

| 数据库 / 表 | 列数 | 现场主键与索引 |
|---|---:|---|
| A / `customer_orders` | 12 | 无；`order_id` 仍为候选键 |
| A / `production_orders` | 16 | 无；`wo_id` 仍为候选键 |
| A / `operations` | 16 | 无；`op_id` 仍为候选键 |
| A / `operation_dependencies` | 4 | 无；`id` 仍为候选键 |
| B / `inventory` | 11 | `PRIMARY(inventory_id)` |
| B / `atp_commitments` | 16 | `PRIMARY(commitment_id)` |
| B / `inventory_inbound` | 7 | `PRIMARY(inbound_id)` |
| B / `purchase_orders` | 6 | `PRIMARY(po_id)` |
| B / `work_center_calendar` | 6 | `PRIMARY(calendar_id)` |
| B / `work_center_shifts` | 6 | `PRIMARY(shift_id)` |
| B / `work_center_maintenance_schedule` | 7 | `PRIMARY(maintenance_id)` |

A = `ontology_demo_database`；B = `cognitive_platform_data`。A 无索引，B 每表仅一个可见 BTREE 主键。A 的候选键唯一性、空键、关联数据及历史行数状态均为 **NOT_RUN**，不能从结构推断。

现场脱敏证据（本地忽略目录）：`.venv/be05-live-schema-1795190110129.json` 与同名 `.status`。JSON SHA-256：`c027cccc84c1743d62c0f4fc1a28ab5b2c79d0f751b8e94f6b31596a375406d8`。

## 仍缺失

| 项目 | 状态与原因 |
|---|---|
| B1 / C1 / A5 正式持久化位置 | **BLOCKED / 未确认。** 只读取项目 `.env` 非秘密定位键：本机 3306，`MYSQL_DATABASE=Ontology_Demo_Database`（业务来源库，不是平台元数据库）；仓库内无模块正式连接装配。已认证账号可见的迁移表签名仅出现于 `ecp_b1_be03_test`（B1 7 表）、`ecp_c1_be04_test`（C1 3 表）、`ecp_a5_be05_test`（A5 2 表）。这确认三个隔离环境，不等于证明所有账号视角下不存在正式库；不指定或复用隔离库作为正式库。 |
| 可信 G1 及正式账号 | **BLOCKED。** 应用入口仅健康路由；仓库中 B1/C1/A5 的实际实例装配位于测试，未找到批准的可信 IdentityProvider / PolicyProvider、正式服务连接工厂、正式操作者或服务账号。没有用测试身份或数据库权限绕过 G1。 |
| B1 1.1.0 授权读包 | **BLOCKED / NOT_RUN。** 缺正式位置、确切 `(domain, model, version)` 与可信 `b1.read` 调用，无法通过 `B1Service.read_package/browse` 核验登记包摘要与原始成员。未直查 B1 业务表；未将原件或隔离记录当成正式登记。 |
| C1 正式登记条件 | **BLOCKED。** 公共服务、隔离迁移及 11 表真实结构已具备；仍缺正式落点、可信 `c1.read/register`、正式资源清单和实际 ID 分配责任、来源归属及两套非秘密 `credential_ref`。实际 ID 和修订获准读回后，才能把快照绑定到 A5 的可信类型输入。 |

## 最小下一步申请

请先指定**一个已有的正式元数据库/服务入口、可信操作者和现有最小权限账号**，并给出 B1 1.1.0 的确切模型键及 C1 已批准的查询范围。仅批准通过公共 B1/C1 服务做授权只读验证：B1 核对包及成员摘要，C1 核对现有来源和资源、登记权限前提与凭据引用责任；**不需要重复采集 11 表，也不批准登记或任何写入**。若实际不存在正式库或 G1 装配，应先决定复用与装配方案，另行审查，不隐式扩大授权。

已停止，等待负责人确认；C1 正式登记、A5 候选写入及 G2-ONTOP 均未执行。

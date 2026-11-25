# BE-05｜G2-ONTOP 启动通过，A/B 只读账号待提供

2026-11-21（北京时间）。项目负责人批准独立 G2-ONTOP，按 [PoC 优先门禁](BE-05_s3_poc_first_delta_20261121.md) 使用非生产临时来源；这不是正式 C1 登记或 C1→A5→C2 持久化闭环。未执行账号创建或授权，该项需另批。

| 检查 | 状态 | 实际证据 |
|---|---|---|
| Ontop 启动 | **PASSED** | 从 `C:\ontop` 用本机 PowerShell 调用 `& 'C:\ontop\ontop.bat' --version`、`help validate`、`help query`，三项均退出 `0`；Ontop 5.5.0。Temurin Java 17.0.20.1 读取成功。此前沙箱内的启动失败未在本机 PowerShell 复现。 |
| 组件 PoC 输入 | **PASSED（离线）** | 执行助手重用已核验的 11 表结构、B1 1.1.0 原件和本地内存候选。未使用正式 C1 资源或修改既有 A5 记录。 |
| A/B 账号 | **BLOCKED** | 交互窗口两组均未提供账号，分别记录 `READ_ONLY_ACCOUNT_NOT_PROVIDED`；未尝试数据库认证。助手退出 `2`。 |
| A/B JDBC、仅聚合准入、OBDA validate、固定 SPARQL query | **NOT_RUN** | 未连接业务数据库、未生成密码配置、未执行查询或启动 Endpoint。S2 A5 验收不变，正式 C1 闭环未验证。 |

脱敏状态：`.venv/be05-g2-ontop-1795191220885.status`。无数据库写入、账号变更、TTL 或既有成果改动。

## 最小恢复条件

由管理员预置或提供两套回环专用账号：A 仅对 `ontology_demo_database` 四张白名单表拥有表级 `SELECT`；B 仅对 `cognitive_platform_data` 七张白名单表拥有表级 `SELECT`。表范围以[现场结构报告](BE-05_s3_live_schema_readiness_20261120.md)为准；不得有库通配、角色继承、转授或写权限。凭据在本机窗口隐藏输入，不发送到聊天。若未预置且希望由 Codex 代办，单独批准仅建这两个本机账号及上述表级授权；不得扩大既有账号权限。

账号具备后恢复已获批的 G2-ONTOP：先确认授权无扩张和数据库目标，再分组执行固定准入、`validate`、`query` 和只读后验。本轮在账号门禁停止。

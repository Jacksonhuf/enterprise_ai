# BE-05｜S3 A/B 真实 Ontop 组件 PoC

2026-11-21（北京时间）。项目负责人批准独立 G2-ONTOP、创建两个回环只读账号及按需替换 A 组密码。**ONTOP_POC_A = PASSED；ONTOP_POC_B = PASSED（仅 COMPONENT_POC / NO_FORMAL_C1_REGISTRATION）**。S2 的 `A5_CORE=PASSED` 不变；正式 C1 登记、隔离持久化的 C1→A5→C2 闭环与生产部署仍未验证。

## 账户与安全边界

- `be05_ontop_a_ro@127.0.0.1` 只获 `ontology_demo_database` 4 张批准表的表级 `SELECT`；`be05_ontop_b_ro@127.0.0.1` 只获 `cognitive_platform_data` 7 张批准表的表级 `SELECT`。创建前检查同名冲突、实例及列表；两组连接均核实身份、无强制/活动角色和授权白名单，无库级授权、写权限或转授。管理员只用于授权的账户操作，先关闭才跑 PoC。
- A 组后续两次密码输入均返回 MySQL 1045。按补充授权用随机强密码直接替换旧密码，无空密码窗口，权限不变，B 密码不动。只将 A 的环境文件存放于 `%LOCALAPPDATA%\BE05-Local\ontop-a-1795192025878\A.mysql.env`；仅核验文件存在、目录关闭继承且文件 ACL 只授当前 Windows 用户，未回显内容。临时 JDBC properties 在使用后移除；不改仓库 `.env`。
- 未修改业务表、TTL、BE-03/BE-04、C1/A5 持久化或既有账号权限。没有 Endpoint、跨库联邦或试写；SQL 准入和后验仅有固定投影/聚合，回执不含业务明细或秘密。

## 实跑结果与诊断

环境：Ontop 5.5.0、Temurin Java 17.0.20.1、MySQL 8.4.11、MySQL Connector/J 26.10.0。使用现场 11 表结构和 B1 TTL 1.1.0，在内存用既有 A5/C2 代码派生；临时资源标识不是正式 C1 ID。

| 项目 | A 组（00:27:41） | B 组（00:24:20） |
|---|---|---|
| JDBC / `validate` / `query` | **PASSED**；两个 CLI 均退出 `0` | **PASSED**；两个 CLI 均退出 `0` |
| 真实 SQL 准入及后验 | 55 项；表计数 4/4/12/8；后验相符 | 52 项；表计数 9/2/2/2/70/0/0；采购匹配 2；后验相符 |
| 固定 SPARQL 聚合（全部与预期一致） | 订单 4、工单 4、关联工序 12；订单工单边 4、工单工序边 12；依赖及正向边 8、反向 0；日期/小数/时间戳各 4，布尔 12，非空报废量 0 | 库存及完整数量模型各 9、ATP 2、在途 2、班次和维护各 0 |
| OBDA SHA-256 | `07fcaf0a98b83ee5c61134fc6078d7fdb6f781ec7393d489048d44728eb28244` | `0de2d69d39862cc9ca69d576bdd2fa066e886e042e54f1a0907c98d0da1fee16` |

首次 A/B SQL 准入通过，但 `validate` 均退出 `1`，未执行 `query`。用故意无效驱动、不含真实凭据或 JDBC 目标的设置离线复现：Ontop 将 properties 位置作为 URI 解析，拒绝 Windows 反斜杠绝对路径。改为从获准工作目录传同卷相对 POSIX 路径后，离线诊断推进到预期的无效驱动错误。随后真实 B 用已证实的 PowerShell 相对路径调用通过；A 使用已修复 runner 路径处理并替换密码后通过。离线诊断看到 Ontop 对部分 `xsd:boolean` range 的 OWL 2 QL 警告；A 的显式布尔映射查询 12 条仍通过，不声称支持完整 OWL 推理。

实际命令形态（从各组产物目录执行，路径均为相对值）：

```powershell
& 'C:\ontop\ontop.bat' validate -m $obda -t $ttl -p $profile
& 'C:\ontop\ontop.bat' query -m $obda -t $ttl -p $profile -q $fixedQuery -o $result
```

脱敏证据位于项目忽略目录 `.venv/`：首次 `be05-g2-ontop-run-1795191405723.status`；B `be05-g2-ontop-retry-1795191757283.B.json` 及同名基址状态；A `be05-g2-ontop-a-reset-1795192025878.A.json` 及同名基址状态。回执含实际验证项、预期/实得及映射/查询摘要。

## 仓库改动与回归

- `scripts/poc/be05/run.py`：CLI 从产物目录以同卷相对路径读文件，拒绝跨卷参数。`scripts/poc/be05/README.md` 记录 Windows 路径限制。
- `backend/tests/unit/test_a5_ontop_poc.py`：补同卷相对路径和工作目录回归。目标测试 15 项通过；安全离线回归 201 项通过、1 项真实 MySQL 按门禁跳过，退出 `0`，仅既有 Starlette 弃用警告。真实组件结果不依赖这些离线测试。
- 未执行正式登记或生产变更。隔离闭环如需继续，按既有报告另批 B1/C1/A5 的精确隔离身份与持久化操作，不将本次组件通过作为正式集成证据。

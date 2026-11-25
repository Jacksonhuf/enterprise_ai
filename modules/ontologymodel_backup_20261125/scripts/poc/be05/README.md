# BE-05：C2 / Ontop 5.5.0 独立 PoC

**当前状态（2026-11-21）**：A/B 两组真实组件 PoC 已通过；`C1_A5_C2_INTEGRATION` 仍为 `BLOCKED / NOT_RUN`。详见 [S4 最终验收](../../../docs/development/reports/BE-05_s4_final_acceptance_20261121.md)。下文运行步骤不构成追加执行授权；非生产演示可使用已留存的脱敏聚合，不必重连真实业务库。

本目录没有业务 Mapping 权威，也没有 JDBC 凭据。`candidates.candidate` 是创建 A5 候选的配方；真实运行环境须传入已授权的 B1 1.1.0 包锚点、经 C1 确认的引用和 `StructureReader`。配方参照仓库种子及 BE-04 DDL，只用于组装待审查输入；A5 持久修订才是 `derive` 的输入。测试 `fixture-*` 不能用于声称真实登记或联调通过。

## S1 离线验证

从仓库根运行，不启动服务或外部组件：

```powershell
$env:PYTHONPATH = 'backend/src'
$env:PYTHON_DOTENV_DISABLED = '1'
$base = Join-Path (Resolve-Path .venv) ('be05-pytest-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp $base backend/tests/unit/test_a5_ontop_poc.py
```

读取 B1 原件和声明式 DDL 作为离线 fixture，检查两组分别派生、原字节/摘要、SQL 投影、方向、大小写/Unicode/转义字符原始键、类型标记及 NULL 跳过。SQLite 仅模拟投影，不验证 MySQL 方言、Ontop 百分号编码、OWLAPI 兼容性或 JDBC。

## S3 运行步骤（需另行取得 G2-ONTOP）

1. 先确认未改动的 TTL 1.1.0、A/B 专属 C1 引用和结构快照。生产 G1/C1 未就绪时，应停止；仅在另行批准替代来源方案后，可做标注为非生产、无正式 C1 引用闭环的独立组件 PoC。
2. 确认 `C:\ontop\ontop.bat --version`、`help validate`、`help query`、Java 17 与 MySQL JDBC 26.10.0 驱动。只使用本机 `127.0.0.1:3306`，A 组 `ontology_demo_database` 的 4 表，B 组 `cognitive_platform_data` 的 7 表。分别准备独立表级 `SELECT` 账号；禁止宽库权限、角色带来的写权限、DDL 和 `WITH GRANT OPTION`。管理员须独立确认无强制角色或其他继承权限；不执行试写探针。
3. 复制对应模板到获批、仓库外、受 ACL 保护的路径，由操作员填写 `jdbc.user`/`jdbc.password`。每个配置恰好四项无转义 ASCII Java properties，模板空值不能运行。不要把密码放入命令行、仓库或报告，不打印文件内容，不启用 Ontop DEBUG 日志。
4. 在受控 Python 入口装配授权后的 A5 服务，按组调用 `run_group(service, evidence, mapping_id, revision, "A"/"B", ontop=..., properties=..., directory=...)`；`directory` 必须仓库外且不存在，避免覆写。入口核对预期 JDBC URL，再使用同一配置账号在只读事务内检查权限、表计数、投影解析、空/重复键、失配或非精确 JOIN 端点、超出 0/1 的标志及 B 组两条采购引用。失败即停，不调用 Ontop。没有正式安全装配时不要用开放授权替代。
5. 入口从各组产物目录启动 CLI，文件参数使用同卷相对路径、分隔符为 `/`；Windows 本机 Ontop 5.5.0 会拒绝带反斜杠的绝对 properties 路径。下列变量须从各组产物目录取相对值。A/B 单独执行、不启动 Endpoint。`validate` 或 `query` 失败、空 CSV、字段/计数差异均阻断。查询失败不能仅凭进程退出码为 0 判成功。

```powershell
& 'C:\ontop\ontop.bat' validate -m $obda -t $ttl -p $localProperties
& 'C:\ontop\ontop.bat' query -m $obda -t $ttl -p $localProperties -q $fixedQuery -o $csv
```

回执记录 A5 修订、B1 摘要、C1 引用、结构/OBDA/查询指纹、MySQL 与 Ontop 版本、计数和异常分类。CLI 内部依次独立连接，不与预检共享一致性事务；实跑须在数据稳定窗口，查询后复核计数，若漂移则不作为同一基线证据。目录保留策略和诊断原始内容由操作员审批；日志只报非敏感摘要。

**固定预期**：A 组 4 个订单、4 个工单、12 个关联工序、4/12 条 `triggers`/`contains`、8 条前序→后序且反向 0；B 组 9 个库存及完整四维数量、2 条 ATP、2 个在途物料和 2 条独立采购引用，班次/维护各 0。A 组属性词法和 NULL 预期参考种子（`scrap_quantity` 0 条非空）；真实数据改变时先复核再决定是否调整预期。DATETIME 不补造业务时区；运行词法/编码仍需验证。

**OPEN / DEFERRED**：不虚构采购单/逐日日历语义、在途库存归属或跨库 ATP 订单边；不解析复杂 JSON，不计算未确认 `overlap_percentage`，不把每单位加工时间假定为工序总加工时间。班次/维护保留空表结构，不伪造 WorkCenter 端点和维护属性。A/B 候选的值对象 IRI 用独立命名空间，保留原键，**不宣称兼容 BE-04 图实例 IRI 或跨图身份融合**。

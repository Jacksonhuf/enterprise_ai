# LOCAL-01 一次性审批单

状态 **已批准并执行通过**。以下保留为本轮审批边界和恢复参考。实际结果见 [LOCAL-01 执行记录](../../../../docs/07-optimization/06-execution-records/T04_ABC_LOCAL-01_本机初始化执行报告.md)。离线包 1.0.0 的发布清单 SHA-256 为 `3d49ed209c43e513714be3bc9615c130562a9b6390facaf9d68c4d5080826125`。

## 1. 请先提供本机只读预检

1. MySQL Workbench 打开已获准的项目连接（本机 3306）。打开并运行 [LOCAL-01_mysql_preflight.sql](LOCAL-01_mysql_preflight.sql)，保存结果网格到本机非秘密文件。成功标志为返回 UUID 摘要、三个目标 schema 的实际可见性、对象/字段列表、入出向外键/视图引用和触发器/例程/事件。历史 UUID SHA-256 前缀为 `6b9d0cbbf615`。若授权看不到依赖，由管理员从现有获准会话核实，权限不足时不得将空结果当作没有依赖。
2. 在 [本机 Neo4j Browser](http://127.0.0.1:7474/browser/) 使用已获准项目身份认证。先运行 [LOCAL-01_neo4j_preflight.cypher](LOCAL-01_neo4j_preflight.cypher) 的 `SHOW DATABASES` 部分。确认实际数据库属于 `manufacturing-neo4j` 后，若名为 `neo4j` 执行 `:use neo4j`，其余语句逐条运行。成功标志为实际库名、明确旧批次、外部节点数、跨边界关系数及约束/索引列表。预检只看类别和数量。
3. 回复预检结果的本机文件路径，或确认现有安全入口可供本任务只读与执行使用。列出需要继续使用两个 MySQL 库或旧图的本机应用。凭据留在 Workbench、Neo4j Browser 或本机经批准的安全入口。CLI 只使用该入口或本机交互式隐藏输入。

当前工作区未发现已批准的自动连接引用。实测端点为 `MySQL84` / 3306（8.4.11）和 `manufacturing-neo4j`（5.26.32 Community，`manufacturing_neo4j_data` 卷，7474/7687）。认证后的库、表和图边界待确认。

## 2. 集中审批范围

| 对象 | 请求批准的范围 | 出现差异时 |
| --- | --- | --- |
| 正式管理库 | 同一已核实 MySQL 实例，新建 `cognitive_platform_metadata`，依 1.0.0 的 17 个迁移形成 29 张现行管理表。唯一初始化行是既有迁移持有的术语 guard。 | 如同名库存在，停止新建并复核归属与实际结构。 |
| 原始和事实 MySQL | 原始库只替换清单内 25 张旧同名表，并创建 6 张新表。事实库只替换旧 7 张同名表，并创建 4 张新表。按 [精确对象清单](LOCAL-01_SCOPE.json) 的表名操作，保留两个 schema。 | 存在额外对象、跨范围外键/视图、触发器、例程、事件、不同消费者或库身份不一致时，停止受影响范围并提交兼容方案。 |
| Neo4j | 专用容器中实际确认的单一 graph DB。只评审 `BE04Entity` 旧节点、其内部关系及唯一 `BE04LoadBatch {dataset:'be04-supply-chain'}` 标记的替换，旧批次须唯一且与库所有者记录相符。新写入仅 `T04SupplyChain` 及本包 227 条具名关系，旧约束留作恢复证据。 | 历史批次、归属未证实，存在外部节点/边或新命名空间重叠时暂停。短时停机纳入同一次明确批准。 |
| 运行影响 | 所有者确认短暂停读写窗口、使用旧字段和旧图的客户端及回滚责任。旧 A4/BE-08/ONTOEXEC/Go 前端契约继续沿原版本。 | 共享宿主的改动或 D/E/F/G 上线协调转 LOCAL-02。 |

真实删除或重建必须在批准的维护窗口内通过备份恢复门禁。待认证预检补齐后，对确认过的范围集中批准一次。若结果符合本清单且覆盖所有边界，回复预检结果和批准可合并提交。未明确认可的库、消费者、边界对象或停机动作排除在外。

## 3. 获批后的备份、恢复与成功标准

在仓库之外的受限本机目录保存备份及 SHA-256。暂停具名写入者后生成读备份，记录审批号、实例摘要、对象集合、客户端退出码、文件大小和摘要。

### MySQL

仅对已核实的表清单各做一份导出。Windows 以 `--result-file` 产生文件。`$backup` 指已批准的仓库外现有目录，`$mysqlBackupUser` 是本机已批准的备份身份。模板从模块根运行。 [MySQL 8.4 mysqldump](https://dev.mysql.com/doc/refman/8.4/en/mysqldump.html)

```powershell
$scope = Get-Content -Raw -LiteralPath 'scripts/initialization/supply_chain/validation/LOCAL-01_SCOPE.json' | ConvertFrom-Json
$dump = 'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysqldump.exe'
foreach ($entry in $scope.mysql.schemas) {
    $file = Join-Path $backup ($entry.schema + '.sql')
    if (Test-Path -LiteralPath $file) { throw "Backup exists: $file" }
    $tables = @($entry.replace)
    & $dump --protocol=TCP --host=127.0.0.1 --port=3306 --user=$mysqlBackupUser --password `
        --single-transaction --no-tablespaces --set-gtid-purged=OFF --skip-add-drop-table `
        --skip-add-locks --skip-triggers --default-character-set=utf8mb4 --result-file=$file `
        $entry.schema @tables
    if ($LASTEXITCODE -ne 0) { throw "mysqldump failed: $($entry.schema)" }
    Get-FileHash -Algorithm SHA256 -LiteralPath $file
}
```

仅在对象全为 InnoDB 基表、已检查触发器/例程/事件和跨范围依赖且写入冻结时直接采用模板。扫描归档确认 `CREATE TABLE` 精确名单、文件结束、大小与哈希，禁止输出备份行。所有者签认恢复验证。如果需要实际恢复演练，必须已有获准隔离设施，本任务不另建平行 schema。没有可接受的恢复证据时停在门禁。

按外键拓扑处理获准旧表，子表先行，作业遇错中止。用 1.0.0 的 SQL 按 schema 独立加载，DDL 隐式提交，DML 在每库各一个事务。新管理库只有通过不存在性检查才显式创建。恢复时保持读写隔离，先核对部分结果，按审批只处理已创建的新对象，再将完成校验的 SQL 归档导入原 schema。复核结构、范围与既有连接指针。

### Neo4j

Community 的离线 dump 需要停止目标容器。仅在批准短时停机并确认目标库专用后，记录容器镜像 ID、data 卷、图数据库名及状态。用同一镜像和原 data 卷，在隔离网络中以 `neo4j-admin database dump <实际库名> --to-path=/backups` 将该库导入专用备份目录。复核镜像本机 `dump --help` 和 `load --help`，支持 `load --info` 时检查归档格式与数据库名。备份门禁签认后启动原容器。仅用一个图数据事务按已确认的精确标签和批次替换旧子图并运行参数化装载。失败回滚该事务。已提交后的恢复使用获准的同库归档恢复，重新核验卷、批次标记、范围计数与约束。 [Neo4j Docker 离线归档与恢复](https://neo4j.com/docs/operations-manual/current/docker/dump-load/)

验收从源 31 表 392 行、事实 11 表 226 行、管理库 29 个实际定义、图新版 137 节点 227 条关系开始。还要验证新表字段/键、每表完整有序内容、源/事实一致、图节点和关系的 ID、端点、来源、属性及与 MySQL 的同源一致性。验收以审定工件为基准，仅建管理库或只追加新图均不满足整体目标。

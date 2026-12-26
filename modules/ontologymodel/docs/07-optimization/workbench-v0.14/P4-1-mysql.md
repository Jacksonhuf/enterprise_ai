# P4-1 · C1 真实持久化及接口验收

2026-12-25 · [阶段实施结果](P4.md#p4-1-实施结果) · [ABC 接口契约](../../../contracts/C1_workbench_provider.md) · [F/G 交接](interfaces.md#p4-资源与映射交接) · [真实验证入口](../../../backend/tests/integration/p4_resources_mysql.py)

**PASSED**　本机 MySQL 8.4.11。ABC 提供方经 FastAPI TestClient 使用真实 C1 仓储和物理库只读连接。10 个路由均有实际请求，7 个独立 Python 进程完成 63 次调用（含预期拒绝）。各进程使用已认证 Windows 操作员和本机开发应用，复用 G1 双身份授权，独立生成进程内会话，范围限定为本次验证。审计回调仅在进程内核对。

**NOT_RUN**　Go 转发、Vue 交互、真实 G 策略及审计落库、预发布环境、Neo4j 在线访问、文档上传与解析、Ontop 取数。图与文档验证到 C1 元数据持久化及无权访问拦截。映射发布与运行启用在 P4-2、P4-3 验证。本轮未修改供应链初始化、业务库表及数据、图实例、根契约或 F/G 工程。

## 备份、迁移与权限

1. 目标为 127.0.0.1 的 3306 端口，实例摘要 `6b9d0cbbf615`，库 `cognitive_platform_metadata`。32 张表均为 InnoDB。变更前 C1 有 8 个来源、26 个资源、21 条来源关联，来源和资源均为修订 1。
2. 单事务备份目录为 `%LOCALAPPDATA%\T04Backups\P4-C1-20261225-110305-6e271c\`，含 metadata.sql、manifest.json 及验证后的 verified.json。SQL 共 1,925,262 字节，SHA-256 为 `695CABB9CB6CA8C97E119EAF06B7F078BCFC360EB04730BC9EFDB6016EFEFEFB`。导出完成标志、32 张表名和备份前后校验值一致，未做恢复演练。备份留在仓库外。
3. 手动执行 [002_source_enabled.sql](../../../scripts/migrations/c1/002_source_enabled.sql)，文件 SHA-256 为 `71DF7B608691CC11CC6070FDDF6F01DF4DEF0ECC9003FE6031FFB25E9EDFD0BC`。新增 c1_source.enabled，TINYINT UNSIGNED、NOT NULL、默认 1，0/1 检查约束已强制执行。存量 8 项均启用且修订不变。当前实例不重复执行，普通服务启动时不迁移。
4. 对现有 t04r1_c1@127.0.0.1，在 c1_source 与 c1_resource 各增 UPDATE，在 c1_resource_origin 增 DELETE 以便同事务替换关联。三表原 SELECT、INSERT 保留。未授予来源表和资源表的 DELETE。使用 t04r1_erp_ro 与 t04r1_facts_ro 各自只读访问获准班次表，未新增物理库授权。管理员不参与业务接口写入。
5. 旧 LOCAL-02 按初始化时的权限集和字段结构核对，不能作为迁移后的全量验收。若需回退，应先停止工作台写入、保留验证证据，另行确认恢复或撤权范围。直接删除启停列会丢失停用信息。

## 七进程结果

独立标识 `p4-test-6e271cdbe1249a50`。来源后缀为 erp、facts、graph、docs，资源在对应来源 ID 后加 -item。测试范围由宿主限定，不应将这些 ID 加入供应链候选目录。

| 阶段 | PID | 请求数 | 验收结果 |
|---|---:|---:|---|
| register | 2952 | 14 | 确认测试范围为空，检查配置并登记 4 个来源和 4 项资源。仅做配置检查时物理连接次数为 0 |
| discover | 12744 | 16 | 重新装配，目录无凭据和位置。回读图批次、文档归属、资源说明与血缘。两库分别枚举、读取结构、探测可用性。错误摘要返回 409，撤销应用结构权限后返回 403 且未访问物理库 |
| edit | 4000 | 6 | facts 来源及资源分别改至修订 2，关联批次从 v1 替换为 v2。重复保存、旧来源写入、旧结构读取均返回 409 |
| disable | 26136 | 6 | 重新核对名称、血缘及结构，停用 facts 来源，修订 3 |
| resume | 9832 | 7 | 停用状态跨进程保留，探测返回 SOURCE_DISABLED，未打开物理连接。重新启用到修订 4，旧选择失效，新选择探测通过 |
| stop | 22732 | 5 | 在测试授权目录中停用 4 个来源 |
| verify | 18004 | 9 | 重开后 4 项资源仍可回读，发现请求全部被停用状态拦截，未访问物理库 |

**物理结构实测**　ontology_demo_database 和 cognitive_platform_data 的 work_center_shifts 均返回 shift_id、wc_id、shift_name、start_time、end_time、available_days，主键为 shift_id。列名、类型和可空性逐列与独立 SHOW COLUMNS 结果一致。两个 native_digest 均为 `7c0b5f47a0497b3981b9d73d530b65e6c2c6437236ab7c12358df23f7a6df60b`。首次选择摘要分别以 7701f55f、daa9e9f4 开头，facts 编辑后变为 ef4e0cd4，重新启用后变为 a87ef936。F10 需携带双修订与完整 digest，禁止仅凭表名或相同结构摘要复用旧选择。

**最终对账**　仍为 32 张表，其中 29 张非 C1 表 CHECKSUM 不变。逐行核对 55 条原始 C1 记录的迁移前字段摘要均未变化，原 8 个来源全部启用。现有 12 个来源、30 项资源、22 条关联。新增的 4 个来源全部停用，4 项测试资源和 1 条 v2 关联留存供追溯。旧初始化脚本的 JSON 缺键差异已在 [SCU-25](supply-chain-issues.md#资源与映射) 更新。

## 复验方式

真实验证不由 pytest 自动运行。每轮新标识用 p4-test- 加 16 位小写十六进制。以模块为工作目录，PYTHONPATH 指向 backend/src，启用断言。按表中顺序分别启动独立进程调用 `exercise(metadata, readonly, operator, run, phase)`。metadata 为仅连接现有 C1 账号的工厂，readonly 按 erp_ro、facts_ro 分发只读连接，operator 为已认证、限时、可撤销的本机 DevelopmentAuthority。凭据通过受保护的本机连接工厂解析，不写入测试文件。复验会新增测试记录，须按授权范围运行。异常中断后可单独执行 stop 停用该标识下已创建的来源。

本轮隔离回归 167 项通过，1 条 Starlette TestClient 依赖弃用告警。未变更依赖。

```powershell
python -B -m pytest -q -p no:cacheprovider --tb=short backend/tests/unit/test_c1_metadata.py backend/tests/contract/test_c1_contract.py backend/tests/contract/test_t04_c1_a5_structure.py backend/tests/contract/test_t04_c1_graph_access.py backend/tests/contract/test_int02_abc_provider.py backend/tests/contract/test_abc_composition.py backend/tests/contract/test_p4_c1_workbench.py
```

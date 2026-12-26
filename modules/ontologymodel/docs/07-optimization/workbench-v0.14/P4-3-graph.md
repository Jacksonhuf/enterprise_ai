# P4-3 · 图映射及跨模块验收

2026-12-25 · [P4 收口](P4.md#p4-3-实施结果与-p4-收口) · [图明细契约](../../../contracts/A5_graph_workbench_provider.md) · [F/G 交接](interfaces.md#p4-资源与映射) · [供应链问题](supply-chain-issues.md#资源与映射)

## 验收范围

| 项目 | 手段和实际结果 |
|---|---|
| 真实 A5 与 C1 | FastAPI TestClient 使用本机 MySQL、现有 Windows 操作员和开发应用双身份，18 次工作台请求。读取旧清单、发现结构、检查、保存、核版、发布、同号重试、对账、读取和撤销。发布仅产生一条操作，未调用 C2 |
| 真实 Neo4j | 现有 manufacturing-neo4j，5.26.32 Community。原有受控容器读取器核验结构和授权事实。正向 BL-02 取得 ALT-01、ALT-02 共 3 节点 2 边，反向从 ALT-01 取得 1 边。已核对 6 个获准字段与离线投影。越界起点及错误代次被拒绝，超深返回 429，撤销后返回 409 |
| 通用查询 | 另以同一批次和原有授权核对 [通用读取器](../../../backend/src/cognitive_platform/domains/c_resources/c1_neo4j.py)的固定参数化 Cypher。通过容器只读 cypher-shell 执行结构和事实查询，两条边，ALT-01 为 APPROVED、ALT-02 为 REJECTED。Python 驱动的 session、参数和超时在隔离测试中检查，未以正式独立 Bolt 账号联调 |
| 通用性与拒绝 | 图书馆 TTL 的两个类具有同名标签。完整 IRI、复合键、反向存储、边属性、重复清单、错误归属、批次、模型版本、撤权、读取中依赖变化、超限、空邻边和异常均有测试。旧图清单摘要保持兼容 |
| 关系链 | 复用 [P4-1 的 MySQL](P4-1-mysql.md)及 [P4-2 的 Ontop 实测](P4-2-mysql.md)。本轮重新执行关系链、C2 运行指针、失效与故障、B2 结果和事实读取的隔离回归，未重启或改写原部署 |

**仍待联调**　Go 转发、Vue 页面、正式 G 策略及审计落库、正式图查询账号、获批 FACTS 和 RESULT 的真实端到端读取、组件重启与备份恢复演练。本次使用既有本机授权和只读执行模式，未验证数据库账号级只读隔离。没有对初始化模型执行失效操作，也未把历史结果作为本轮实测计数。

## 备份及收尾

- 操作前核验本机平台元数据库 cognitive_platform_metadata，实例摘要 `6b9d0cbbf615`。单事务备份 32 张 InnoDB 表，复核导出完成、表清单和校验值。未执行数据库迁移、初始化或增量授权。
- 备份在 `%LOCALAPPDATA%\T04Backups\P43-20261225-121103-60909f6b`，含 metadata.sql、manifest.json 和 verified.json。SQL 共 2,731,762 字节，SHA-256 为 `1F25C3A927B2C80B912756434F17DE0C357889F298E72914D724DAC9A4ADBE51`。备份未放入 Git。
- 独立编号 `p43-test-60909f6b-graph`。发布操作 `7f2773565c51b5f9f0b5d30fd5421d8d` 已完成，正式修订 1、发布代次 1。撤销后独立进程复读修订 1、代次 2、REVOKED，保留测试记录供审计。
- 仅 a5_mapping、a5_mapping_revision、a5_mapping_formal、a5_publish_operation 校验值变化。排除本次标识后，原 41 条 A5/C2 记录摘要全部一致，其余 28 张表校验值未变。该标识下 C2 运行槽数为 0。
- Docker Desktop 和 Neo4j 在宿主上原已运行。初次在沙箱内无法访问 Docker 管道，沙箱外只读查明实际状态。收尾确认容器仍在运行，未启停组件、改动图数据或写业务事实库。

## 复验和差异

[独立验证驱动](../../../backend/tests/integration/p43_graph_mysql.py)仅在显式传入已核准的只读授权、身份、审核器、连接工厂和有效性回调后运行。check 阶段首次因测试身份缺 c1.physical 返回 403，在测试进程补入精确资源范围后通过。run 在 finally 中撤销，stop 供中断收尾，verify 独立回读。再次写入使用新的独立标识和相应授权。不得以本次测试发布代替原映射的专业审批。

[新增 P4-3 契约测试](../../../backend/tests/contract/test_p43_graph_workbench.py)覆盖 27 项。最初 4 项复现批次不一致未拒绝和零邻边被拒绝，修复后通过。合并 32 个文件共 752 项通过，1 条 Starlette TestClient 的 httpx 弃用警告。模块目录下设置 PYTHONPATH 为 backend/src，核心测试命令如下。

```powershell
python -B -m pytest -q -p no:cacheprovider --tb=short backend/tests/contract/test_p43_graph_workbench.py backend/tests/contract/test_t04_c1_graph_access.py backend/tests/contract/test_p42_mapping_workbench.py backend/tests/contract/test_p4_c1_workbench.py
```

合并回归在 [P4-2 用例范围](P4-2-mysql.md#收尾与复验)上增加 P4-3、可信宿主、BE07、BE08 和供应链集成契约。沿用 SCU-26 的 Git 原始 LF 旧 TTL 临时副本，未改工作区 TTL。通用图读取、清单重复项和版本校验补强后重跑隔离回归，未再次写实库。

上述核心命令单独复跑 110 项通过，已包含在 752 项中。范围内 git diff --check、Python 语法和 192 个本地链接的目标路径均通过检查。

### 本轮文件

以 modules/ontologymodel 为根，涉及 23 个文件。源码位于 backend/src/cognitive_platform。已跟踪 7 个文件相对 HEAD 增加 390 行、删除 64 行，另有 16 个未跟踪文件。计数包含前期工作区改动，不能视为本轮净增量。

| 目录 | 文件 |
|---|---|
| 源码入口与装配 | a5_publish_enable.py、abc_provider.py、c1_workbench.py、mapping_workbench.py、graph_workbench.py、workbench_rest.py |
| domains/a_assets | a5_model.py、a5_graph.py、a5_service.py、a5_validation.py |
| domains/c_resources | c1_graph_access.py、c1_neo4j.py |
| backend/tests | contract/test_p43_graph_workbench.py、integration/p43_graph_mysql.py |
| contracts | BE-05_a5_mapping_contract.md、A5_workbench_provider.md、A5_graph_workbench_provider.md |
| 当前文档目录 | README.md、P4.md、P4-3-graph.md、P4-supply-chain.md、interfaces.md、supply-chain-issues.md |

未改 F/G、根协议、D/E、供应链初始化或旧验收脚本。业务差异和历史脚本的兼容问题分别记录在 SCU-22、SCU-27。

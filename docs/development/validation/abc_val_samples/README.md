# ABC-VAL 脱敏样例

主报告见 [A/B/C 底层存储与数据链路](../ABC-VAL-07_abc_storage_and_data_lineage_guide.md)。

| 文件 | 来源和阅读方式 |
| --- | --- |
| [database_schema_and_samples.json](database_schema_and_samples.json) | 25 张表的仓库 DDL 定义。A1 来自现场已打开的 MySQL 行。三表 KEY 片段来自原夹具，并由 ABC-VAL-04 真实 MySQL 全行对照支持。历史服务读回另列。 |
| [b1_key_excerpt.ttl](b1_key_excerpt.ttl) | 原始 B1 1.1.0 TTL 的 14 个声明，保留原前缀和声明正文。 |
| [a5_mapping_example.json](a5_mapping_example.json) | 从源码和实测资源引用复现的完整 Candidate。已用当前 C2 配置摘要和工件字节对验。原始 A5 行时间和操作者未复制。 |
| [c2_config_example.json](c2_config_example.json) | 当前运行回执、摘要一致的 C2 配置投影及工件校验。完整 `runtime_status` 原始行未读取。 |
| [c2_mapping_excerpt.obda](c2_mapping_excerpt.obda) | 当前真实工件的 6 个 Mapping 块，未包含连接 properties。 |
| [c2_key_queries.sparql](c2_key_queries.sparql) | 按固定 KEY 授权范围和当前确切配置重编的三条 SPARQL。按块阅读。 |
| [ontop_key_reformulated.sql](ontop_key_reformulated.sql) | ABC-VAL-04 的真实 Ontop 诊断 SQL。三条 SQL 原文摘要与当前运行证明均匹配。 |
| [key_query_readback.json](key_query_readback.json) | 当前调用/证据 ID 和校验结果。历史 C2 返回及范围引用单独保留。 |
| [be08_evidence_examples.json](be08_evidence_examples.json) | 当前 KEY 运行通过的证据关联、历史真实 MySQL 受权读回及离线实际记录结构。 |
| [a4_context_responses.json](a4_context_responses.json) | 三个级别和 DISCOVER 的实际离线 HTTP 原始响应。当前 KEY 授权引用及耗时为真实冒烟投影。 |
| [module_service_samples.json](module_service_samples.json) | 实际离线 A2/A3/A6/B1/C1 Service 响应。保存格式以迁移为准，B1 包成员用名称、字节数和摘要投影。 |
| [workbench_api_offline_responses.json](workbench_api_offline_responses.json) | 实际离线 FastAPI 的状态、四个查询操作、证据、跨用例拒绝。样例 ID、时延与当前部署相互独立。 |

当前与历史 ID 都关联到专用合成场景，授权范围引用与摘要供对账。文档不含口令、连接 properties、HTTP 认证头或临时登录令牌。`NOT_VERIFIED` 表示没有取得对应当前原始响应或物理行。

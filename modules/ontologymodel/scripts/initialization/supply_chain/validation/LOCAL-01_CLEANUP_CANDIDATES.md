# LOCAL-01 后续清理候选

本次只交付依赖清单。实际清理待消费者切换、恢复证据和所有者单独批准。

| 类别 | 候选范围 | 已知依赖及评审条件 |
| --- | --- | --- |
| 历史 ABC 试验库 | `abc_issue_fix_c2_meta`、`abc_issue_fix_meta`、`ecp_a123_be06_test`、`ecp_a5_be05_test`、`ecp_abcval_meta`、`ecp_b1_be03_test`、`ecp_be08_test`、`ecp_be10_meta` | 先前管理员按指定管理表名筛得。检查测试、CI、本机应用、审计及回滚依赖。 |
| 历史 BE-11 / BE-12 管理库 | `ecp_be11_0cdba636_meta`、`ecp_be11_9efec54b_meta`、`ecp_be11_b3c58aa8_meta`、`ecp_be11_f0704bd9_meta`、`ecp_be12_4e9b8997_meta`、`ecp_be12_5d1e898d_meta`、`ecp_be12_8d05b36d_meta`、`ecp_be12_a2de5785_meta` | 同上。历史查询范围只覆盖匹配的结构名。 |
| 旧图专项 | BE-04 映射、旧标签约束和批次标记、空占位 `scripts/data_setup/neo4j/load_graph.py` | 旧图标签有可能为实际客户端使用，旧脚本也为历史验证和回退证据。需要证明消费者迁移完毕才评审退役。 |
| 旧业务 SQL 和配置 | 原 SQL、BE-04 复制/验证、BE-05 Ontop A/B 配置、旧 `c2_minimum` 和固定样板 | 原 SQL 有 ABC-VAL、BE-11 和测试引用。旧 BE-04 核验依赖旧结构摘要。旧 C2 配置等新正式版本通过再评审。 |
| 受保护对端 | ONTOEXEC `upstream_src/create-database.sql`、SQLite 数据、旧订单号、Go 接入、D/E/F/G 配置与约定 | 用户确认 ONTOEXEC 旧订单和 SQLite 不纳入本次替换。 |

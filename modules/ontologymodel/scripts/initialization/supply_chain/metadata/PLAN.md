# P-01 新管理库方案（GP）

目标 `cognitive_platform_metadata`。用户 2026-12-11 人工 MySQL 查询未返回此库，同一查询返回源/事实 25/7；筛选 16 个历史 schema 中的 100 条管理表匹配记录。查询来自用户管理员会话，当前任务只使用其非敏感结果作为离线输入。历史结果不证明完整权限或依赖分布。创建前由已获准管理员再次确认实例、实际库可见性与所有者；若目标已存在，暂停创建并评审复用方案。

| 顺序 | 既有权威及表定义（合计 29） | 分层依赖和决定 |
| --- | --- | --- |
| 1–4 | A1、A2、A3：`a1_asset`、`a2_asset_metadata`、`a3_asset_responsibility`、`a3_asset_responsibility_history` | A2/A3 到 A1，责任历史到 A3。复用身份、JSON 元数据和责任修订。连续改进现有类型 CHECK，保留 B1/B2/B3/C1/A5。 |
| 5 | A6：`a6_asset_lifecycle_event` | A1 FK；保持专业版本、审批、逻辑有效性和回退指针。 |
| 6 | B1：`b1_model`、`b1_version`、`b1_member`、`b1_entity`、`b1_annotation`、`b1_review`、`b1_reference` | 模型、版本、成员、实体、注释、审核与引用的物理 FK 保留。独立 TTL 原包仍是业务语义权威。 |
| 7 | B2：`b2_object`、`b2_version`、`b2_term_guard` | 版本归属对象。已有迁移会创建 guard 单例供术语检测，此为基础设施记录，无历史或演示知识导入。 |
| 8–9 | B3：`b32_version`、`b3_version` | 空的旧 B3.2 表保留为输入兼容用途。新内容走 B3 分类服务；无需执行 `copy_b32.py`。 |
| 10 | C1：`c1_source`、`c1_resource`、`c1_resource_origin` | 内部源/资源/文档/来源边引用；存 `credential_ref`。实际图、MySQL DDL 留各自原生权威。 |
| 11–14 | A5：`a5_mapping`、`a5_mapping_revision`、`a5_mapping_formal`、`a5_publish_operation`、`a5_ordinary_association` | 数据写入归 A5；Mapping 版本链的 FK 保留，普通关联独立。C1 资源、B1 和 A1/A6 版本为逻辑引用，审核和发布状态不得借工件伪造。 |
| 15 | A4：`a4_search_projection` | 由 A4 以授权 A1/A6 和专业读取重建投影。 |
| 16 | C2：`c2_runtime_slot`、`c2_runtime_config` | 运行配置 FK 到槽，派生正式 A5/B1/C1；保存版本/依赖摘要和配置状态。 |
| 17 | BE-08：`be08_runtime_evidence` | 旧查询关联证据保留结构。新 FactPorts 需要 G 持久整包服务和逐集合回执。 |

输出 [计划及源文件摘要](../package/metadata/plan.json)、[新库显式 DDL](../package/metadata/01-create-target.sql) 和 [按顺序复用的域迁移](../package/metadata/02-reused-migrations.sql)。切换只复用现有连接接口及 [MYSQL_DATABASE 配置样例](local.env.example)。当批准时把 `MYSQL_DATABASE` 指向经核验的正式管理库，注入域服务专用身份。普通应用启动没有自动迁移。共享宿主的连接路由、跨模块化治理状态或正式的迁移增补均独立评审。D/E/F/G 实际存储及审计票据维持现有所有者和生命周期。

## LOCAL 前置、实施和回退

1. 确认库不存在才使用明确的新建脚本，按批准的 migration 身份运行。若存在则先对比表/注释/列/索引/物理或逻辑引用、履历、角色、完整权限及消费者。历史 schema 与旧记录均保持。
2. 审核输出文件摘要、空库范围和客户端停错行为，逐迁移记录已应用位置。DDL 隐式提交。发生部分失败时中止 A/B/C 写入，以迁移账和已批准备份产生的结构差异继续修复，避免对有改动的表重跑起始 DDL。
3. 经 A/B/C 现有服务登记新版本。已有正式可兼容业务定义优先采用其精确版本；演示工件只增加新版所需的资产/资源/配置。禁止向域私表批量灌数据。
4. 切换失败时恢复原宿主目标与有效指针，仅还原已批准受影响对象。检查拒绝、撤销、影响的版本、备份可恢复性以及 D/E/F/G 正式消费者。旧试验库不进入写入或回退清单。
5. 无演示包启动和异域 TTL/A1 已在隔离应用测试中验证。C1、A5、B2、A6 的存量契约和回归也通过。统一库真实迁移兼容和任意不同业务真实宿主验证待 LOCAL。

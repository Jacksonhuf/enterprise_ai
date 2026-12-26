# P5-3 · 预计可用与跨模块验收

2026-12-25 · [P5 交付](P5.md#p5-3-实施记录与阶段验收) · [ABC 接口](../../../contracts/B22_workbench_provider.md#p5-3-明细来源与下游消费) · [D 消费与证据](../../../../../ontoexec/docs/workbench-v0.14/P5.md)

## 实库变更

- 本机 MySQL 8.4.11，平台元数据库 cognitive_platform_metadata，33 张 InnoDB 表。迁移前用 mysqldump 一致性备份，核对建表数、完成标识、备份前后表校验及 SHA-256。文件位于 `%LOCALAPPDATA%\T04Backups\P53-20261225-141750-d19fa237\metadata.sql`，3,311,778 字节，摘要 `EB09B946C5118078FF3E1417A39BD95DA0A91A2042CCF28467A9D8A704503C85`。未做恢复演练。
- 经确认执行 [004_metric_fact_review.sql](../../../scripts/migrations/b2/004_metric_fact_review.sql)，在原 purpose 枚举末尾追加 FACTS。首次指定 INPLACE 被 MySQL 拒绝，复核原表未变后以默认算法执行一次单列修改。历史四项审核摘要相同，原 B2 账号仍只对该表 SELECT、INSERT。未加新表或权限。回退接入时先停用新增明细装配，保留已写入的 FACTS 和审计记录，不直接缩减枚举。
- 事实及原始业务系统只读。原五项指标仍保持既有版本。原 projected-availability@2 摘要前缀 ac9513bbe1d8。两次验证分别创建独立专业版本和映射，未将测试审核授予初始化资产。

## 验收路径

1. 复用 P4-2 的独立 A5 发布、C1 核验与本机临时 Ontop 5.5.0（JDK 17.0.20.1）。测试宿主使用本机登记操作者与应用双身份，业务查询使用只读身份。测试预期对照由两个数据库的库存与在途快照独立计算。业务读取经 C2 和 Ontop。未用对照值替代实际结果。
2. [ABC 验证入口](../../../backend/tests/integration/p53_fact_mysql.py)在 private_ontop 上下文内执行 verify(run, auth, verifier, readonly, mappings, runtime, channels, host, connect, support, execute)。使用全新 p53-test- 加八位十六进制标识，通过受保护配置传入连接和凭据引用。support 指向 D 的 metric_facts，execute 为 [进程内验收函数](../../../../../ontoexec/tests/p53_inproc.py)。P53_EVIDENCE_DIR 为本机独立验证目录。普通应用与 pytest 不会自动启动真实验证。
3. 选择 P-N、M002、EA，观察点 2026-06-01T00:00:00Z，需求日 2026-06-10。来源确认库存为他单占用，只有在途项应用 SHIPPED 或 CONFIRMED 及到货日不晚于需求日的条件。按[SCU-31](supply-chain-issues.md#业务指标专项)保留未解析状态字段的阻断。测试使用已审核的独立口径，未将模拟字段登记为 B1 属性。
4. FastAPI TestClient 执行静态检查、保存、发布和同键重试，重新装配 ABC 后读取正式版本、检查绑定、调用 /facts。D1 验证真实 A4 执行上下文、专业版本及授权，D2 再通过进程内 C2 获取独立回执、计算并复核。D3 在独立 SQLite 测试库写入并回读证据。开发宿主将 A4 和授权请求接到本机服务，未使用线上网关。
5. 独立键集合分别为 INV-01/02（现货 50 + 70，预留 10 + 20）、IN-01/02/03（在途 15 + 25 + 30）。排除过期、异厂、取消及迟到行。不重复计算库存快照中的在途合计。正式计算 **120 − 30 + 70 = 160.0000 EA**。错误直连会得到 410，隔离测试验证 C2 拒绝错误贡献。第二轮另验用户或应用缺少 IN-03 时均在读取前返回 403，错计划版本同样拒绝。

## 两轮证据

两轮快照摘要均为 `40a2809d6c51e752cb89b917e2126cbcf21ddfd87392fc1c1c04ca5acc197869`。每轮取得对应的 DEFINITION 及 FACTS 两条审核。回执可按下列标识在本机受保护的 C2 记录与独立 D3 证据库中对账。

| 项目 | 首轮 | 增补拒绝场景复验 |
|---|---|---|
| 独立标识 | p53-test-d19fa237 | p53-test-3a6e82de |
| B2 对象 | 2ae6622075b8408bb45a6c7460326ae4 | 9759530106de4c068802861dc179b583 |
| A1 身份 | f432531a00854f58a29c99cac8d804a7 | b14bb06162f945d88614fb7941dd25ad |
| /facts 回执 | facts.57b57dd5c6ddad1f64db25865862bac1a282fae7bb7a249ea5b5304d3c2d645c | facts.224b28dab85571bbf5bb591ec9b8b095d86e017887480e49dc9b338f2f96c721 |
| D 对应 C2 回执 | facts.8afc4ea14821b805814a1b2d1308325ca2b31729a17738b95cfd9c1486a435aa | facts.0aad891b3c00c05ae8c49301f079e8f255cd8a2d3aba5184c9d173bebfecdad6 |
| D3 证据 | evd_8759e83e5df64feeba19e1dbcd0fb18f | evd_bc873e0467dc4f80a99d98ec2e4cd027 |
| 独立证据库（备份目录下） | p53-c78c0d8bc28f4bd1828ca3f411db87f2.db | p53-35e5a8fe209148788ff55b301ec3a15b.db |

**收尾**　实库复核两稿均已完成，无待确认请求。两资产 A6 修订 1 为 EFFECTIVE，修订 2 为 INACTIVE。两条测试映射代次 2 REVOKED，运行指针为空。临时进程 19844、19988 已关闭。原 t04-stock-facts 仍指向配置 1，迁移前 50 项原映射、配置摘要比对一致。保留审核、版本与执行证据，未配置常驻测试服务。

**边界**　开发宿主的固定授权、切片和来源核验仅适用于该验证。生产审核与撤销适配器、正式 G 与 Go/Vue 联调、E 服务调用及跨批次扩展 NOT_RUN。

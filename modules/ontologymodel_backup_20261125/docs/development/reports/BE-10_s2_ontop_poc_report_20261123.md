# BE-10 S2 隔离 MySQL 与 Ontop 执行报告

2026-11-23，北京时间。负责人明确批准 GATE-DB、GATE-CREDENTIAL、GATE-ONTOP 的 [专项范围](BE-10_special_gate_request_20261123.md)。管理员通过本机 PowerShell 窗口遮蔽输入。新账号口令在运行进程中生成及传递，Ontop 通过其 CLI 支持的 `ONTOP_DB_PASSWORD` 接收只读口令。执行记录来自 [脱敏机器回执](BE-10_s2_isolated_readback_20261123.json)，SHA-256 为 `e4e194e1af473a87c40ad980a163e5a2d0434fb5a56d82d1ec26eadfce476802`。

## 环境与实测

| 项目 | 实际证据 |
|---|---|
| MySQL | 8.4.11，本机回环，实例 UUID 与专项指定相同。显式应用核准两份 SHA-256 脚本，创建 `ecp_be10_meta` 与 `ecp_be10_facts`，独立核对 4 行合成事实，两个只读身份均被服务器拒绝 UPDATE。 |
| C2 真库 | `python -B -m pytest backend/tests/integration/test_be10_c2_mysql.py -q -p no:cacheprovider --basetemp <run>/db-test`，`BE10_MYSQL_L3=1`，Python 3.13.8、Connector/Python 26.7.0。退出 0，1 项通过。验证真实回滚、并发存储生成两条唯一修订、跨连接精确读回。 |
| Ontop | 本机实际直接 Java classpath CLI `--version` 退出 0，5.5.0；Connector/J 26.10.0，Temurin 17.0.20.1。初次沙箱执行 `ontop.bat --version` 因批处理访问/ClassPath 退出 1，改用已安装分发的等价 Java 入口。Apache 2.0。 [官方发行](https://github.com/ontop/ontop/releases/tag/ontop-5.5.0) · [许可及运行方式](https://ontop-vkg.org/guide/) |
| 真实加载 | 本机进程执行 `Ontop validate -m mapping.obda -t ontology.ttl -p poc.properties` 退出 0。独立 CLI Endpoint 仅监听 `127.0.0.1:18710`。真实 HTTP ASK 候选探测和五条 SELECT 成功。 |
| 坏候选 | `Ontop validate -m invalid.obda -t ontology.ttl -p poc.properties` 退出 1，原不可变端点五条固定查询复测依旧通过。C2 指针、同依赖 last-good 与并发切换由离线服务负测覆盖。 |
| 清理终态 | 执行器终态 `ISOLATED_COMPONENT_COMPLETE`，Ontop 本次进程已停止，三个新账号已锁定，隔离库和无秘密取证产物按授权保留。 |

交互入口为 `python -B -m scripts.poc.be10.isolated_run <run> --approved-isolated-run`。pytest、组件命令和坏候选各自的实际结果由回执记录。探测由该入口进程内调用。

## 实际版本和数据范围

- 配置修订 1，配置摘要 `464d030a36cbd9ede3b10e54b36a315d4f22eb8138f23974a45d4a3b55c7ecb3`。
- OBDA 摘要 `fbb34f1e0ef8f1aefd65c3a1fd82cf6abb5a72f6e3896e175d4533c7f58ffff2`，派生 TTL 摘要 `1ba8f04ade36469c50a6272431060ca1b58d78b63cb8326ed5265a0da299058d`。
- 两组类查询分别得到合成行 1、2 和 3、4。布尔属性得到两条与独立事实一致的 true/false。关系仅返回 1→2，2→3 被排除。第二组聚合为 2。实际生成 SQL 将主体允许 ID 作为常量关系与事实 ID 相等连接。关系查询同时约束 `parent_id` 与目标 ID。计数在 SQL 中对受限集执行。证据来自本次端点在进程内采集的 [官方查询日志格式](https://ontop-vkg.org/guide/advanced/logging.html)。
- 夹具验证使用有界行数和 HTTP 字节/时长预算。实际 SELECT 响应符合限制，生成 SQL 含外层 LIMIT。生产参数、JDBC 取消和整体负载尚无测量证据。

`C2_DB_REAL=PASSED`（隔离仓储读回、回滚及并发修订）。`ONTOP_COMPONENT_FIXTURE=PASSED`（真实组件与合成事实）。`POC-ONTOP-01=PARTIAL`。正式 B1/A5/C1/A6 权威装配、C2 正式确认激活链和 G1 正式范围尚未贯通同一次实测。以上结果可证明限定形状的下推机制，真实 G1 联合验收仍待正式提供方。

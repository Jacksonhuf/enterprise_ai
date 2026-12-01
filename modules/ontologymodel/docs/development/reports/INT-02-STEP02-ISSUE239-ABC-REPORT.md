# INT-02-STEP02-ISSUE239-ABC-REPORT

执行日期 2026-11-30（Asia/Shanghai）。**状态为已最小修复，静态回归通过，真实空库验收 `NOT_RUN`。** 本报告用于 A/B/C 交付评审和后续 #239 验收。

## 1. 基线、来源和归属

| 项目 | 核验结果 |
|---|---|
| Git 起点 | `C:\enterprise-cognitive-platform`，`master`，HEAD `5a1273af7dad5b77f52f96e32b9237c9b6a2a7f7`。暂存和未暂存均为 0，已有未跟踪文件 `docs/development/reports/INT-02-STEP01-ABC-PROVIDER-REPORT.md`。本地上游记录 ahead/behind 为 0/0，远端实时状态未核验。 |
| 实际交付物 | `scripts/data_setup/mysql/create-database.sql` 是本仓库内定位到的唯一同名交付候选，受 Git 跟踪。原始 blob 为 `82fb8fcf1c747799c7897a63240fded68c6be56b`，文件历史从 `5d47cdc16b6403529059940b50ca4e2a92027fe3`（2026-11-18，`chore: establish project baseline`）起在此路径维护。 |
| 权威与用途 | A/B/C 交接指南明确将该路径指定为 `SC-SEED` 供应链样板的结构和数据源。BE-00 记录原始大小 26,490 字节，ABC-VAL 记录的种子 SHA-256 与本次修复前 Windows 签名一致。BE-11 与 ABC-VAL 从该文件取选定表或校验基准，BE-04 的数据准备为另行定义的投影和复制流程。当前仓库未找到生成该交付文件的生成器。 |
| 与 #239 关联 | 附件转述 Ubuntu 24.04 / MySQL 8.0.46 上的历史 `ERROR 1064 (42000)`。本地文件精确复现“五处缺空白”和第 491 行裸标记的缺陷特征，且交接指南指向同一路径，足以确认本仓库修复对象。历史失败回执未附输入 SHA，历史输入与本次修复前文件的逐字节同一性尚未核验。 |

[项目指令](../../../AGENTS.md#L79) · [正式基线索引](../../00_current_project_baseline_index.md) · [A/B/C 交接指南](../handoffs/ABC_module_integration_guide.md#L174) · [BE-00 基线](BE-00_backend_baseline_report_20261119.md#L138) · [ABC-VAL 原件指纹](../validation/ABC-VAL-01_scenario_baseline_and_execution_plan.md#L43) · [BE-11 数据准备](../../../scripts/poc/be11/README.md#L3) · [BE-04 数据准备](../../../scripts/data_prep/be04/README.md)

## 2. 根因、复现与最小修改

静态复现从 Git 基线和实际工作区检查注释上下文。MySQL 的 `--` 行注释要求后接空白或控制字符。第 215 行位于 `production_orders` 表的 `routing_id` 定义之后，其余四处为行首说明。第 491 行的 `/NO INSERT/` 处于语句之间，未使用 SQL 注释界定。该标记原文保留在合法行注释中。 [交付 SQL](../../../scripts/data_setup/mysql/create-database.sql#L215) · [标记位置](../../../scripts/data_setup/mysql/create-database.sql#L491)

| 原行号 | 实际位置 | 修改 |
|---|---|---|
| 215 | `production_orders.routing_id` 内联注释 | `--` 后加一空格 |
| 491 | 语句间标记 `/NO INSERT/` | 前置 `-- ` |
| 492、502、511、554 | 班次、换型、维护窗口、路线模板依赖的行首说明 | 各在 `--` 后加一空格 |

另更新 `scripts/poc/abc_val/scenario.py:21` 的共享 `SEED_DIGEST` 一行。该常量由 ABC-VAL 夹具、真实运行输入清单和 BE-11 的种子校验直接使用。保留原始字节校验，沿用此工作区的 CRLF 签名约定。Linux Git 检出的 LF 文件另有传输/验收摘要，直接 MySQL 导入不经过该 Python 校验。未改写历史回执中的原摘要。 [共享签名](../../../scripts/poc/abc_val/scenario.py#L21) · [夹具校验](../../../backend/tests/fixtures/abc_val.py#L69) · [输入清单](../../../scripts/poc/abc_val/real_database.py#L71) · [BE-11 校验](../../../scripts/poc/be11/isolated_run.py#L65)

| 文件形态 | SHA-256 |
|---|---|
| 修复前 Windows CRLF 原件 | `8cc1c199aa6c6bd6662d68dd9183df96ce79bc75d2ca83a01a5cd403e5888c7e` |
| 修复后 Windows CRLF 工作区 | `54e2283cefea2c4dd2166727d830128db1de9ee86d5c233a077831bf1a80c882` |
| 修复后 Git/LF 交付文本 | `394a6b355e6dbe6e25cbb17e4863259f7beff598b5d041cbe695d8403eacd1d0` |

## 3. 静态回归结果

| 已执行检查 | 结果及边界 |
|---|---|
| 标准库静态断言，`.venv\Scripts\python.exe -I -B -S -` 从 stdin 运行 | 退出 0。对照 `git --no-optional-locks show HEAD:<path>` 比较 6 处允许变更，其他 SQL 字节在统一行尾后逐字节相同。断言保留工作区 CRLF，无原裸标记或缺空白注释。既有块注释、其他合法行注释及数据字符串均未改变。 |
| SQL 结构和数据清单 | 25 条建表，21 个 INSERT 区段的字节完全相同，共 172 个样板行元组。DDL 可执行内容、列定义、顺序、字符集、主键和关系数据未发生变化。源文件只声明一处主键 `customers.customer_id`，没有声明 FK，订单等业务引用另查。 |
| 摘要消费回归 | 用 Python AST 只读取 `SEED_DIGEST`，与工作区种子 SHA-256 相等，验证 `scenario.py` 其余字节等于 HEAD。未导入项目。 |
| Git diff | `git --no-optional-locks diff --check` 退出 0。两处跟踪文件合计 7 行替换。Git 提示 `scenario.py` 的 LF 未来可能按本机配置转换为 CRLF。实际文件行尾未改变。 |
| 运行验证 | MySQL 8.0.46 导入、应用启动、依赖安装、PoC、pytest、数据库/组件连接均为 `NOT_RUN`。本轮断言针对已定位的缺陷和差异，未用 MySQL 服务端执行语法分析。 |

关键样板预期来自脚本文本。`customers`、`customer_orders`、`finished_items` 各 4 行，`inventory` 9 行，`inventory_inbound`、`atp_commitments` 各 2 行。`work_center_shifts`、`work_center_setup_matrix`、`work_center_maintenance_schedule`、`routing_operation_dependencies` 各 0 行。 [订单定义](../../../scripts/data_setup/mysql/create-database.sql#L44) · [库存定义](../../../scripts/data_setup/mysql/create-database.sql#L287) · [承诺定义](../../../scripts/data_setup/mysql/create-database.sql#L467)

## 4. 后续真实空库验收（NOT_RUN）

### 审批及副作用前置

- 负责人和 DBA 确认专供本次验收的 Ubuntu 24.04 / MySQL 8.0.46 实例、服务器版本、隔离边界、合成样板及批准的参考快照。若实际版本不同，单独记录，不能视为完成指定版本验收。
- 脚本第 1 行含 `CREATE DATABASE IF NOT EXISTS Ontology_Demo_Database`，指定 `utf8mb4` / `utf8mb4_general_ci`。后续 DDL/DML 使用未限定库名，文件内无 `USE`。批准范围必须绑定脚本指定库名，并给客户端明确指定这个库。由获准维护流程预建同名空库，确认无任何表、视图或现有业务数据。导入账号须能执行文件中的建库语句并对该库进行建表和插入，具体权限由 DBA 在专用实例核定并最小化。
- 静态检查未发现 `DROP DATABASE`、账号/权限 DDL、全局设置、`LOAD DATA`、文件读写语句、MySQL 可执行版本注释或其他显式跨库路由。DDL/INSERT 仍会产生持久副作用。失败后保留日志，清理或重建仅按预先批准规则由环境负责人处理。脚本不适合在已装载库上重复运行。 [建库声明](../../../scripts/data_setup/mysql/create-database.sql#L1) · [历史副作用核验](BE-00_backend_baseline_report_20261119.md#L145)

### 执行与验收记录

1. 从拟交付提交直接取 `scripts/data_setup/mysql/create-database.sql`，记录 commit、文件路径、实际字节 SHA-256、版本和目标环境标识。Linux LF 应与上表相符。记录连接选定的默认库、`@@version`、SQL mode、字符集和排序规则。执行前独立确认目标 schema 为空。
2. 由授权人员将交付文件直接作为客户端标准输入。下方登录配置名为占位，须替换为 DBA 批准的隔离连接配置，`$seed` 指向原始交付文本。保留标准输出、标准错误及退出码，禁用遇错继续执行。输入不做手工预处理。

   ~~~bash
   mysql --login-path=APPROVED_ISOLATED_LOGIN --default-character-set=utf8mb4 \
     --database=Ontology_Demo_Database --show-warnings < "$seed" > import.log 2> import.err
   import_rc=$?
   ~~~

3. 要求退出码为 0，每条语句均无 SQL 错误。若出现 1064、1046、授权/版本错误或只导入一部分，记录原始行附近的脱敏错误并判为未通过。复验环境必须重新符合空库前置。
4. 用独立授权读回对照批准快照。列出全部 25 个表、逐表核对 `SHOW CREATE TABLE` 或 `INFORMATION_SCHEMA` 的列、类型、默认值、引擎、字符集、主键及现有约束，并用 `COUNT(*)` 核对每表行数，合计应为 172。抽查 `SO1001`、`SO1002` 的客户 ID、成品 ID、数量及承诺版本，检查订单能在客户/成品表匹配，承诺能在订单表匹配。抽查库存的物料、地点、在手、在途、预留与可用数量，按业务范围核对成品/组件参考键并记录批准快照中的例外。业务关系检查用查询实现，保持原 DDL 约束。
5. 交付脱敏日志、退出码、前后表与行数清单、模式与样本对照，记录异常或差异、审批范围和清理状态。由 A/B/C 与环境方审阅后更新 #239 的验收状态。

## 5. 交付、团队同步和待确认

| 文件 | 团队交付内容 |
|---|---|
| [SC-SEED SQL](../../../scripts/data_setup/mysql/create-database.sql) | MySQL 8.0.46 目标修复，附两种行尾 SHA-256。团队应通过现有 subtree 流程同步已审核提交，并对验实际验收路径字节。 |
| [共享校验签名](../../../scripts/poc/abc_val/scenario.py#L21) | 与源 SQL 配套交付，供现有 Windows ABC-VAL/BE-11 固定种子校验。 |
| 本报告 | 静态差异、真实验收规程、审批及评论草稿。 |

团队需要签认正式验收环境、空库名与会话默认库、账号及只读复核角色、样板快照、留痕和清理规则。若其此前失败使用独立副本，请提供确切团队路径、提交、SHA 和脱敏失败回执，用于核对同步目标。A/B/C 源文件归属及最小修复已有本地证据，本轮未进入团队目录。

## 6. GitHub #239 评论草案

> 已在 A/B/C 实际交付的 SC-SEED `scripts/data_setup/mysql/create-database.sql` 定位并最小修复 #239。修正了五处 MySQL `--` 后缺空白的注释，并将第 491 行的裸 `/NO INSERT/` 转成合法注释。共享种子校验摘要已同步更新。静态逐字节对照只发现预期的注释差异，25 个建表定义和 21 个 INSERT 区段的可执行内容、数据、顺序均保持，预期 172 行。
>
> 状态为已修复待真实数据库验收。请环境负责人批准专用 Ubuntu 24.04 / MySQL 8.0.46 环境和同名空库、导入账号及清理规则。同步后指定 `Ontology_Demo_Database` 为默认库，将修复后的原始文件直接导入，核对退出码、错误日志、表结构、行数与订单/库存样本及引用。真实导入本轮未执行，#239 保持待验收。

## 7. 起止状态与边界

结束仍为 `master` / `5a1273af7dad5b77f52f96e32b9237c9b6a2a7f7`，暂存区为空。新增于本次任务的差异只有上述 SQL、共享摘要和本报告。原有未跟踪 STEP01 报告保留。平台迁移、A4/C2、B3、应用入口、依赖、其他仓库和远端 Issue 无本轮变更。真实隔离库初始化、数据库连接和组件操作需另行批准。本任务停在报告及修复审核。

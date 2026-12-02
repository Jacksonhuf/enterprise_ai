# ISSUE-002 · A/B/C 建库脚本无法在全新 MySQL 上导入

## 当前状态（2026-12-01）

**已修复。** 5 处 `--` 注释已补空格，`/NO INSERT/` 已改为合法注释。
新增 `scripts/validate-abc-seed-sql.py` 防止回归，并在隔离 MySQL 8.4.13
空实例中直接执行仓库 SQL：

- 25 张业务表创建成功；
- SO1001=180、SO1002=200；
- FG_A100 40/20/20，COMP_CHIP_X1 180/220/60；
- 不需要任何 sed 预处理。

证据见
[test-report-issue-239-seed-direct-import-20261201.md](../development/test-report-issue-239-seed-direct-import-20261201.md)。

| 项 | 内容 |
|---|---|
| 收件人 | **A/B/C 责任人** |
| 提出方 | D/E 联调测试组（扮演 F/G） |
| 日期 | 2026-11-29 |
| 类型 | 缺陷 / 数据脚本 |
| 严重度 | 高（阻塞全新环境搭建） |
| 复现环境 | Ubuntu 24.04 · MySQL 8.0.46 · 空库 |

## 1. 现象

按 README 的建库方式执行：

```bash
mysql -e "CREATE DATABASE Ontology_Demo_Database"
mysql Ontology_Demo_Database < scripts/data_setup/mysql/create-database.sql
```

**两句都失败**，共两个原因，互相独立。

### 问题一：`--` 注释后没有空格（5 处）

MySQL 要求 `--` 后面必须跟**空格或控制字符**，否则不当作注释。

原始（第 215 行）：

```sql
    routing_id VARCHAR(50) NULL,--新增，CustomerOrder → ProductionOrder → Routing
```

报错：

```
ERROR 1064 (42000) at line 211: You have an error in your SQL syntax ...
near '--新增，CustomerOrder → ProductionOrder → Routing
planned_quantity DE' at line 5
```

全文共 **5 处** 这种写法（`--` 后直接跟中文/字母）。

### 问题二：第 491 行有一行非法标记

```sql
/NO INSERT/
```

它既不是 SQL 也不是注释，MySQL 直接报错：

```
ERROR 1064 (42000) at line 491: ... near '/NO INSERT/
CREATE TABLE work_center_shifts (...)'
```

看起来是编辑过程中留下的占位标记（原意应是"本表不插数据"），但没写成注释。

## 2. 影响

| 影响 | 说明 |
|---|---|
| **任何全新环境都建不起来库** | 不是我们环境的偶发问题 |
| 联调无法开始 | D/E 与 A/B/C 的数据面都依赖这个库 |
| CI/容器化部署同样会失败 | 除非有人手工预处理 |

## 3. 我们的临时绕过（仅用于测试，不代表修复）

在导入前做两步预处理：

```bash
# 1) 给 -- 后补空格
sed -E 's/--([^[:space:]-])/-- \1/g' create-database.sql > /tmp/business.sql
# 2) 删掉 /NO INSERT/ 这类标记行
sed -i -E '/^\/NO INSERT\/[[:space:]]*$/d' /tmp/business.sql
mysql Ontology_Demo_Database < /tmp/business.sql
```

绕过之后**导入成功**：25 张业务表 + 17 张平台表 = 54 张，数据与 Onto-SupplyChain 演示库逐值一致（SO1001=180、FG_A100 40/20/20、COMP_CHIP_X1 180/100/220/60）。

## 4. 请修复

建议二选一：

| 方案 | 做法 |
|---|---|
| A（推荐） | 把 5 处 `--xxx` 改成 `-- xxx`；把 `/NO INSERT/` 改成 `-- /NO INSERT/` 或删除该行 |
| B | 在 `scripts/data_setup/mysql/` 下加一个 `import.sh`，内含上述预处理，README 指向它 |

修完后请确认这条命令能在空库一次跑通：

```bash
mysql -e "DROP DATABASE IF EXISTS Ontology_Demo_Database; CREATE DATABASE Ontology_Demo_Database"
mysql Ontology_Demo_Database < scripts/data_setup/mysql/create-database.sql && echo OK
```

## 5. 附：验证数据一致性用的抽样

| 对象 | 值 |
|---|---|
| SO1001 | CUST_VIP_01 · FG_A100 · 180 · 2026-04-10 |
| SO1002 | CUST_KEY_01 · FG_A100 · 200 · 2026-04-12 |
| FG_A100 库存 | 现货 40 / 占用 20 / 可用 20 |
| COMP_CHIP_X1 | 180 / 100 / 220 / 可用 60 |

导入后这些值都能对上，说明**数据本身没问题，只是脚本语法有问题**。

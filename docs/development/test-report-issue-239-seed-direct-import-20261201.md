# Issue #239 A/B/C 建库脚本直接导入报告（2026-12-01）

## 结论

`modules/ontologymodel/scripts/data_setup/mysql/create-database.sql`
现已可直接导入全新 MySQL，不需要手工给注释补空格或删除 `/NO INSERT/` 标记。

新增静态门禁：

```text
python scripts/validate-abc-seed-sql.py
python -m pytest -q \
  modules/ontologymodel/backend/tests/unit/test_abc_seed_sql.py

3 passed
```

门禁检查：

- 引号外不存在无空格 `--xxx` 注释；
- 不存在裸 `/NO INSERT/`；
- 固定演示库和关键表仍存在；
- SO1001、SO1002、FG_A100、COMP_CHIP_X1 种子未被误删；
- 单引号中的 `--not-a-comment` 不产生误报。

## 隔离真实导入

在云服务器启动独立临时 mysqld 数据目录和 Unix socket，不读取或写入现有业务库：

```text
MySQL 8.4.13
tables=25
SO1001 CUST_VIP_01 FG_A100 180
SO1002 CUST_KEY_01 FG_A100 200
FG_A100      on_hand=40  reserved=20  available=20
COMP_CHIP_X1 on_hand=180 reserved=220 available=60
```

测试结束后关闭临时 mysqld 并删除临时数据目录。

## 边界

该证据证明仓库业务种子脚本可直接建立 25 张业务表并写入基线数据。
不包含 F/G 的 17+ 张平台表、生产迁移、真实 A/B/C 服务装配或联合 UAT；
Issue #240 的组件组合入口仍需单独关闭。

# ISSUE-014 · A1 资产登记缺失，A4 目录恒为空

| 项 | 内容 |
|---|---|
| 收件人 | **A/B/C 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-02 |
| 类型 | 数据/环境缺口 |
| 严重度 | 高（不解决则 A4 永远空数组，无法联调） |
| 关联 | #240（装配入口）、`docs/issues/VERIFY-240-host-20261202.md` |

## 1. 现象

按 INT-02 把组件工厂接上真实 MySQL 后，A4 接口已经**不返回 503**，但目录是空的：

```
GET /health                  → 200 {"status":"ok"}
GET /api/a4/assets?limit=3   → 200 {"items":[],"next_after":null}
```

数据库检查：

```sql
SELECT COUNT(*) FROM a1_asset;            -- 0
SELECT COUNT(*) FROM a2_asset_metadata;   -- 0
```

也就是说：**装配通了，但没有可发现的资产**。

## 2. 为什么

我们按 `scripts/data_setup/mysql/create-database.sql` 导入的是**业务数据**（25 张表：订单、库存、BOM、工单、工作中心、供应商等），
没有执行 A/B/C 的**认知资产登记**（A1/A2/A6），所以：

| 表 | 行数 | 作用 |
|---|---|---|
| `a1_asset` | 0 | 资产主体，A4 discover 的数据源 |
| `a2_asset_metadata` | 0 | 摘要/检索字段 |
| `a6_asset_lifecycle_event` | 0 | 生效状态（A4 只列生效） |

## 3. 需要什么（三选一）

| 方案 | 交付物 | 说明 |
|---|---|---|
| **A（首选）** | 一个"最小资产登记"脚本：把 B1 模型、若干 B2 定义、B3 经验登记为 A1 资产，并置为生效 | 我们能直接跑，A4 立刻有数据 |
| B | 一份 ABC-VAL 一键种子（含 fixture SQL + 资产登记） | 更完整，但依赖 Ontop 才能跑通 C2 |
| C | 明确"联调期 A4 只用空目录验收，不看数据" | 那 A4 只能验状态码，验不了业务 |

## 4. 我们的环境

| 项 | 值 |
|---|---|
| 数据库 | MySQL 8.0.46，库名 `Ontology_Demo_Database`，54 张表 |
| 账号 | 可提供只读/读写账号（私聊给） |
| 已导入 | 业务数据 25 张表；A/B/C 平台表 17 张存在但为空 |
| 宿主脚本 | `代码相关/联调harness/abc_host.py`（可复现当前结果） |

## 5. 验收判据

登记后应满足：

```
GET /api/a4/assets?limit=3   → 200，items ≥ 1
GET /api/a4/assets/{id}/context?level=STANDARD → 200，含摘要与版本
```

并能在 D/E 的对话页里回答"有哪些资产/某资产是什么"这类问题。

## 6. 备注

如果资产登记依赖 B1 包导入（TTL），请一并说明：TTL 文件路径、包摘要校验方式、审核步骤。

## 7. 代码交付状态（2026-12-03）

已新增受控最小种子工具
[`scripts/seeds/a1_minimum.py`](../../modules/ontologymodel/scripts/seeds/a1_minimum.py)及操作说明
[`docs/development/A1_minimum_asset_seed.md`](../../modules/ontologymodel/docs/development/A1_minimum_asset_seed.md)：

- `--check` 只读检查固定 TTL、B1 模型/包/审核、A1 绑定和 A6 状态；
- `--apply` 必须显式确认目标库并提供外部审批证据引用；
- 所有写入经 B1/A1/A6 公共领域服务，重复执行幂等，状态冲突失败关闭；
- 自动化测试验证 A4 能发现资产并读取含版本与包摘要的 `STANDARD` 上下文。

当前未在联调环境的 `Ontology_Demo_Database` 执行真实写入，也未完成真实 MySQL、宿主 A4 装配和生产 UAT 验收；相关结论不得标记为 `PASSED`。

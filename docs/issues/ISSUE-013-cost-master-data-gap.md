# ISSUE-013 · 成本类主数据缺失，方案比选只能给 PARTIAL

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（演示数据维护） |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-02 |
| 类型 | 数据缺口 |
| 严重度 | 中（影响"哪个方案划算"这一类问题） |

## 1. 现象

问"标准、加班、替代哪个划算"、"替代料便宜还是加班便宜"时，系统只能回答"不能比较"：

> 当前 A100/SMT-01 验证场景不能给出"标准、加班、替代"的数字成本结论。加班成本因 `work_centers.overtime_cost_rate` 为空而不可计算；替代料 `COMP_CHIP_X1_ALT` 虽有 180 件可用，但 BOM 和库存数据没有单价或采购成本；标准方案也没有额外成本口径。因此三项不能可靠排序，缺失值和缺失成本均未按 0 处理。

实现行为是正确的（没有把缺失当 0），但业务问题答不了。

## 2. 缺哪些字段

| 表 | 字段 | 现状 | 影响 |
|---|---|---|---|
| `work_centers` | `overtime_cost_rate` | 空 | 加班成本无法计算 |
| `component_items` / `finished_items` | 单价（如 `unit_cost` / `standard_cost`） | 无此列 | 替代料、标准方案成本无法计算 |
| `purchase_orders` / `suppliers` | 采购单价或报价 | 无 | 替代料采购成本无法估算 |

实测确认：

```sql
SELECT wc_id, overtime_cost_rate FROM work_centers;      -- 全部为空
SHOW COLUMNS FROM component_items;                        -- 无价格列
SHOW COLUMNS FROM finished_items;                         -- 无价格列
```

## 3. 影响范围

- #284 的两条成本类问题只能 `PARTIAL`
- 任何"方案比选/划算/省多少钱"的问题都答不了
- 不影响：缺口、交期、产能负荷、风险排序（这些已能答）

## 4. 建议

| 方案 | 做法 | 代价 |
|---|---|---|
| **A（推荐）** | 在演示数据里补三类最小字段：`work_centers.overtime_cost_rate`、`component_items.unit_cost`、`finished_items.unit_cost` | 低（加列 + 补几行数据） |
| B | 在 B2 定义里加"成本口径"指标（按工时/按件），数据仍缺 | 中 |
| C | 明确"演示数据不含成本"，产品话术统一回答"不提供成本比较" | 最低，但少一类能力 |

## 5. 验收判据

补数据后：

- `metric.wc.overtime_cost` 能返回非空数字
- "标准/加班/替代哪个划算"能给出三种方案的成本与差额
- 缺失值仍不得按 0 处理（保持现有行为）

## 6. 备注

数据属演示库（`data/upstream.db` + `scripts/data_setup/mysql/create-database.sql`），补字段时两处要同步，避免再次出现"脚本与库不一致"。

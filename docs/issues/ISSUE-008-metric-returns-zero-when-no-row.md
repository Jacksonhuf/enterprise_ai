# ISSUE-008 · 指标在物料无命中时返回 SUCCESS + 0，而不是 EMPTY

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（D2 指标适配器 / D1 校验） |
| 提出方 | D/E 联调测试组（真实 LLM 调用，64 题发散问答） |
| 日期 | 2026-11-29 |
| 类型 | 缺陷 / 受控执行 |
| 严重度 | **高（一票否决级）** |

## 1. 现象

同一个指标 `metric.inventory.available`，物料参数正确时给 60；物料参数是"不存在的东西"时，**照样返回 SUCCESS，值给 0**。

实测（本地 8033）：

| 入参 | status | data |
|---|---|---|
| `item="COMP_CHIP_X1"` | SUCCESS | `{"value": 60, "detail": {"onHand":180,"inTransit":100,"reserved":220}}` ✅ |
| `item="FG_A100"` | SUCCESS | `{"value": 20, ...}` ✅ |
| `item="芯片"`（中文名，库里没有这个 ID） | **SUCCESS** | `{"value": 0, "detail": "无库存记录"}` ❌ |
| `item="NO_SUCH_ITEM"` | **SUCCESS** | `{"value": 0, "detail": "无库存记录"}` ❌ |

## 2. 真实业务后果（已发生）

64 题发散问答里，两题踩中：

| 题 | LLM 做法 | 系统返回 | 业务看到的结论 |
|---|---|---|---|
| 「芯片还有多少？」 | 用中文名"芯片"查可用库存 | SUCCESS / 0 / "无库存记录" | **"芯片可用库存为 0，需补料"**（实际是 60） |
| 「这 20 台能全用吗？」 | 按 SO1001 查可用 | SUCCESS / 0 / "无库存记录" | **"可用为 0"**（实际是 20，且 20 = 安全库存，应判"不能全用"） |

LLM 是诚实的——它照着后端给的 0 说 0。**错的是后端把"没找到"表达成了"等于 0"。**

## 3. 为什么危险

| 表达 | 业务理解 | 后果 |
|---|---|---|
| `EMPTY` | 没有这个物料的记录 | 会去核对物料编码 |
| **`SUCCESS` + 0** | 这个物料有记录，但库存是 0 | 直接下补料单 / 判定缺料 |

这两者在业务上完全不同。这与 D/E 自己的判据冲突：

- `contracts/task_result.schema.json` 里 `EMPTY` 就是为这种情况定义的
- 测试总纲 S-02 明确写："返回 SUCCESS 且 data=0 → 判失败"

## 4. 期望

| # | 期望 | 说明 |
|---|---|---|
| 1 | 指标/查询在**筛选无命中**时返回 `EMPTY`，`data=null` | 不要用 0 冒充 |
| 2 | 若入参是**未知物料 ID**（不在资产允许范围内），返回 `INVALID_REQUEST` 或 `ASSET_UNAVAILABLE`，`detail.field="item"` | 便于调用方自纠 |
| 3 | `detail` 里区分三种情况：`NO_ROW`（无匹配）/ `ZERO_VALUE`（有记录但为 0）/ `MISSING_FIELD`（字段为空） | 现在统一成"无库存记录"，看不出区别 |

## 5. 责任划分（诚实版本）

这条缺陷有两半，我们各认一半：

| 方 | 责任 |
|---|---|
| **F（我们替身）** | 该把"芯片"解析成 `COMP_CHIP_X1`（A4/B1 术语解析），不该把中文名直接当 ID 传 |
| **D/E** | 即使收到中文名/未知 ID，也不能返回 SUCCESS+0；必须 EMPTY 或 INVALID_REQUEST |

修 D/E 这一半，是"受控执行"的底线：**任何拿不到数据的情况，都不能伪装成数据为 0。**

## 6. 复现命令

```bash
curl -s -X POST http://127.0.0.1:8033/d/v1/tasks -H 'content-type: application/json' -d '{
 "task_id":"probe_ok","capability_type":"BASIC_METRIC",
 "target":{"asset_id":"asset:supplychain.inventory"},
 "payload":{"metric_ref":"metric.inventory.available","item":"COMP_CHIP_X1","plant":"PLANT1"},
 "principal_context":{"user_id":"u_manager","roles":["manager"]}}'
# → value 60

curl -s -X POST http://127.0.0.1:8033/d/v1/tasks -H 'content-type: application/json' -d '{
 "task_id":"probe_bad","capability_type":"BASIC_METRIC",
 "target":{"asset_id":"asset:supplychain.inventory"},
 "payload":{"metric_ref":"metric.inventory.available","item":"NO_SUCH_ITEM","plant":"PLANT1"},
 "principal_context":{"user_id":"u_manager","roles":["manager"]}}'
# → SUCCESS + value 0（缺陷）
```

# ISSUE-004 · E 服务对未知/缺失入参静默放行，产出"成功的错结论"

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（E 服务定义与 E-Runtime、D1 校验） |
| 提出方 | D/E 联调测试组（扮演 F/G，真 LLM 调用） |
| 日期 | 2026-11-29 |
| 类型 | 缺陷 / 受控执行与契约 |
| 严重度 | **高（一票否决级）** |
| 复现环境 | 本地 8033，`run.py`，Mock C2/G1，真实 LLM 解析意图 |

## 1. 一句话

同一个服务、同一个目标数量，**参数名差一个词**，结果从"超量 330 件"变成"超量 0 件、未重复承诺"，而且两次都返回 `SUCCESS`，没有任何错误提示。

## 2. 复现

服务：`svc.scenario.qty-increase@1.0.0`

### 2.1 正确参数（新参数字段名是 `new_qty`）

```http
POST /e/v1/services/svc.scenario.qty-increase/versions/1.0.0/invoke
{"input":{"order_id":"SO1002","new_qty":350},
 "principal_context":{"user_id":"u_manager","roles":["manager"]}}
```

返回：

```json
{"status":"SUCCESS",
 "data":{"no_double_commit":false,"over_by":330,"available":20,
         "downgrade_cost":0.0,"reason_chain":["重复承诺超量 330 件"]}}
```

### 2.2 错误参数（真实 LLM 猜成了 `new_quantity`）

```http
POST /e/v1/services/svc.scenario.qty-increase/versions/1.0.0/invoke
{"input":{"order_id":"SO1002","new_quantity":350},
 "principal_context":{"user_id":"u_manager","roles":["manager"]}}
```

返回：

```json
{"status":"SUCCESS",
 "data":{"no_double_commit":true,"over_by":0,"available":20,
         "downgrade_cost":0.0,"reason_chain":[]}}
```

**两次都是 SUCCESS，两次都不报错，结论完全相反。**

## 3. 三个叠加的原因

### 3.1 服务定义里有 `input_schema`，但运行时没有按它校验

```http
GET /e/v1/services/svc.scenario.qty-increase
```

```json
{"input_schema": {"type":"object","required":["order_id","new_qty"],
 "properties":{"order_id":{"type":"string"},"new_qty":{"type":"number"},
               "delay_days":{"type":"number","default":3.0}}}}
```

契约写得很清楚：`order_id` 与 `new_qty` 是 **required**。

但实际调用时：

- 传了 `new_quantity`（未知字段）→ **没有报 INVALID_REQUEST**
- `new_qty` 缺失（required 未满足）→ **没有报错，照常执行**

也就是说：**`input_schema` 只是文档，不是约束。**

### 3.2 未知字段不拒绝

传 `new_quantity` 时，E-Runtime 没有报"未知字段"，而是当作"这个参数没传"。

### 3.3 缺参数不报错，继续算出一个"看起来合理"的结果

`new_qty` 缺席后，服务仍跑完 4 步并返回 `SUCCESS`，只是 `over_by=0`、`no_double_commit=true`、`reason_chain=[]`。

业务人员看到这个，会得到"加 350 台没问题"的错误结论。

## 4. 为什么这条最危险

| 对比 | 后果 |
|---|---|
| 报错（FAILED） | 业务知道"没算成"，会重试或找人对齐 |
| **静默给错结论（本缺陷）** | 业务以为算过了、没问题，据此承诺交期 → 实际超量 330 件 |

这与 D/E 的设计承诺冲突：

- 契约里 `input_schema` 是必填（`service_definition.schema.json`）
- D1 六项校验里有"约束/限额"一项
- README 写明"服务 arguments 必须符合所选版本的 input_schema"（fg-ae-contracts §5.1）

## 5. 期望行为（任选其一，建议 1+2 同时做）

| # | 期望 | 说明 |
|---|---|---|
| 1 | **运行时按 `input_schema` 校验**（当前 schema 已存在，但没被执行） | 契约与实现不一致 |
| 2 | **未知字段直接拒绝**：`INVALID_REQUEST`，`detail.unknown_fields=[...]` | 与"不接受 SQL"同级的严格性 |
| 3 | **缺 required 参数 → `INVALID_REQUEST`**，不得继续执行 | 不能出现"少了参数也能 SUCCESS" |

## 6. 附：LLM 侧的真实表现（可作为正面材料）

同一缺陷下，真实 LLM 的回答是诚实的：

> ④ 结论是什么：不能确认"350 的交期可以维持"——目前只看到可用量 20、超出量 0、降级成本 0.0、未重复占用成立；缺少可行性结论与原因链，因此属于需补料……

也就是说：**LLM 没骗人，是后端给了它一个"成功但缺依据"的结果。** 修好这条，LLM 才能给出真正的结论。

## 7. 复现命令

```bash
# 正确
curl -s -X POST http://127.0.0.1:8033/e/v1/services/svc.scenario.qty-increase/versions/1.0.0/invoke \
  -H 'content-type: application/json' \
  -d '{"input":{"order_id":"SO1002","new_qty":350},"principal_context":{"user_id":"u_manager","roles":["manager"]}}'

# 错误（参数名不对）
curl -s -X POST http://127.0.0.1:8033/e/v1/services/svc.scenario.qty-increase/versions/1.0.0/invoke \
  -H 'content-type: application/json' \
  -d '{"input":{"order_id":"SO1002","new_quantity":350},"principal_context":{"user_id":"u_manager","roles":["manager"]}}'

# 输入契约
curl -s http://127.0.0.1:8033/e/v1/services/svc.scenario.qty-increase/versions/1.0.0
```

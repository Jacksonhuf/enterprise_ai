# 错误码契约 v0.1

D/E 基础接口使用以下 8 类错误码。新增错误必须先归类，归不进去才允许扩展本表。

F/G 内部 HTTP 门面额外支持既有 `fg-ae-v0.3` 契约的
`IDEMPOTENCY_CONFLICT`：同一主体/操作/幂等键对应不同请求摘要时返回
HTTP 409，`retryable=false`。调用方应核对原请求，不自动换键重提。
该兼容扩展单独注册在 `FG_CODES`，不扩展旧 D/E 错误目录或任务结果枚举。

## 1. 结构

```json
{
  "error": {
    "code": "ASSET_UNAVAILABLE",
    "message": "资产 asset:supplychain.customer_order 已撤销",
    "stage": "D1",
    "retryable": false,
    "detail": { "asset_id": "asset:supplychain.customer_order", "asset_status": "REVOKED" },
    "trace_id": "req_9f2c"
  }
}
```

`stage` 取值：`D1`（校验）/ `D2`（执行）/ `D3`（证据）。

## 2. 八类错误

| code | 含义 | stage | 责任方 | retryable | 处理建议 |
|---|---|---|---|---|---|
| `INVALID_REQUEST` | 信封或载荷不符合契约 | D1 | 调用方 | 否 | 按契约修正请求 |
| `AUTHORIZATION_DENIED` | G1 拒绝，或 principal 缺字段 | D1/D2 | 调用方 | 否 | 申请权限或换身份 |
| `ASSET_UNAVAILABLE` | 资产不存在、已撤销、未生效 | D1 | 配置方 | 否 | 检查 A 侧资产状态 |
| `VERSION_INCOMPATIBLE` | 资产/Mapping/运行配置版本不兼容 | D1 | 配置方 | 否 | 重新生成运行配置 |
| `CAPABILITY_UNAVAILABLE` | 能力类型不支持或未启用 | D1 | 配置方 | 否 | 确认能力已注册启用 |
| `EXECUTION_ERROR` | 执行期失败（后端报错、数据源不可用） | D2 | 平台/后端 | **是** | 退避重试 |
| `RESOURCE_LIMIT_EXCEEDED` | 超行数、超时、超步数 | D1/D2 | 调用方 | 可调参重试 | 缩小范围或放宽 limit |
| `INTERNAL_ERROR` | 未预期异常 | 任意 | 平台 | 是 | 报障，带 trace_id |

## 3. 判定优先级

一次请求可能同时命中多个问题，**按以下顺序判定并返回第一个**：

```
INVALID_REQUEST → AUTHORIZATION_DENIED → ASSET_UNAVAILABLE
→ VERSION_INCOMPATIBLE → CAPABILITY_UNAVAILABLE → RESOURCE_LIMIT_EXCEEDED
→ EXECUTION_ERROR → INTERNAL_ERROR
```

理由：先判"请求对不对"，再判"你有没有权"，最后才是"跑不跑得动"。这样调用方拿到的错误最有信息量。

## 4. 各阶段典型触发点

| 阶段 | 检查 | 不通过 |
|---|---|---|
| D1-1 | 信封六字段齐全、类型正确 | `INVALID_REQUEST` |
| D1-2 | payload 无 `sql`/`cypher`/`sparql`/`script` | `INVALID_REQUEST` |
| D1-3 | `capability_type` ∈ 五类 | `CAPABILITY_UNAVAILABLE` |
| D1-4 | 资产存在且 `EFFECTIVE` | `ASSET_UNAVAILABLE` |
| D1-5 | 版本兼容矩阵通过 | `VERSION_INCOMPATIBLE` |
| D1-6 | `G1.decide` = ALLOW | `AUTHORIZATION_DENIED` |
| D1-7 | limit/timeout 在约束内 | `RESOURCE_LIMIT_EXCEEDED` |
| D2-1 | Adapter 返回 ok | `EXECUTION_ERROR` |
| D2-2 | 响应时间 < timeout | `RESOURCE_LIMIT_EXCEEDED` |
| D3 | 证据写入失败 | `INTERNAL_ERROR`（**结果作废，不返回 SUCCESS**） |

## 5. 错误与"空结果"的区别

| 情形 | status | error |
|---|---|---|
| 查询成功但无数据 | `EMPTY` | `null` |
| 数据源连不上 | `FAILED` | `EXECUTION_ERROR` |
| 部分步骤失败但主结果可用 | `PARTIAL` | 可能非空 |

**F 侧必须分别处理这三种**：`EMPTY` 显示"没有符合条件的记录"，`FAILED` 显示"查询失败，可重试"，`PARTIAL` 显示结果 + 降级提示。

## 6. 扩展流程

1. 提出新错误码，说明为何 8 类都装不下
2. 评估对 F/G 的兼容影响
3. 更新本文件与 `task_result.schema.json` 的 enum
4. 三方确认后生效，旧码不删除（只标 `deprecated`）

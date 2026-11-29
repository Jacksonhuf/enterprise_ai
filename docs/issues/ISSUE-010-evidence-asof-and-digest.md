# ISSUE-010 · 证据两处：数据时点为空、结果摘要被截断成 16 字节

| 项 | 内容 |
|---|---|
| 收件人 | **D/E 责任人**（D3 证据） |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-11-29 |
| 类型 | 缺陷 / 证据链 |
| 严重度 | 中（直接影响"可信度"与"可复核"） |

## 1. 数据时点为空（`data_snapshot.as_of = null`）

规则类任务（`BASIC_RULE`，资产 `asset:supplychain.finished_item`）的证据：

```json
"data_snapshot": {"as_of": null, "source": null}
```

**问题**：业务问"这个数是几号的数据"，答不上来。

**对比**：服务调用（`svc.scenario.qty-increase`）的证据里 `as_of = 2026-04-02T08:00:00+08:00`，说明链路是支持这个字段的，只是规则/指标路径没填。

**期望**：
1. 所有能力路径都能给出 `as_of`（取本次读取数据的快照时间）
2. 确实取不到时，`as_of` 保留 null，但要在证据里加 `missing: ["data_snapshot.as_of"]` 并说明原因
3. 前端展示时区分"有时点"与"无时点"，不要都显示"历史验证快照"

## 2. 结果摘要只有 39 个字符（不是完整 sha256）

```json
"result_digest": "sha256:f54316dcbcd999fc5e86a65c7916e6d1"
```

长度 39：

```
"sha256:" (7) + 32 个十六进制字符 = 16 字节
```

而 `sha256:` 的语义是 32 字节 / 64 个十六进制字符（总长 71）。现在被截断成一半。

**影响**：

| 影响 | 说明 |
|---|---|
| 抗碰撞强度降到 128 bit | 对"防篡改"用途仍可用，但与声明不符 |
| 与其他系统对账不一致 | 对方按 64 位比对会全部不匹配 |
| 契约校验 | 若 schema 里写了 pattern，会失败 |

**期望**：要么输出完整 64 hex，要么把字段改名为 `result_digest_128` 并在契约里写清截断规则。**不要叫 sha256 给一半。**

## 3. 复现

```bash
# 取一条规则任务的证据
curl -s -X POST http://127.0.0.1:8033/d/v1/tasks -H 'content-type: application/json' -d '{
 "task_id":"chk_ev","capability_type":"BASIC_RULE",
 "target":{"asset_id":"asset:supplychain.finished_item"},
 "payload":{"rule_ref":"rule.moq.min_batch","inputs":{"qty":120,"min_batch":100}},
 "principal_context":{"user_id":"u_manager","roles":["manager"]}}' | jq -r .evidence_ref

curl -s http://127.0.0.1:8033/d/v1/evidence/<evidence_ref> | jq '{as_of:.data_snapshot.as_of,len:(.result_digest|length),digest:.result_digest}'
# → {"as_of": null, "len": 39, "digest": "sha256:f54316dc…"}
```

## 4. 与可信度打分的关系

按联调测试的评分口径（数据可信 40 分）：

| 项 | 现在 | 影响 |
|---|---|---|
| 数据时点明确（10 分） | 0 | 扣 10 分 |
| 摘要可复核（5 分） | 3 | 截断仍可比对，但折半 |

修好这两项，证据维度能从"部分可信"提升到"可对外"。

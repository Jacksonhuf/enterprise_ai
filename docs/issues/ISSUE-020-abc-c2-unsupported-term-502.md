# ISSUE-020 · C2 不支持的查询形状返回 502，未返回 4xx 契约错误

| 项 | 内容 |
|---|---|
| 收件人 | **A/B/C 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-16 |
| 类型 | 缺陷 / 契约缺口 |
| 严重度 | 低中：错误分类不准，可能触发错误重试；允许形状与文档不一致 |
| 状态 | 已修复并最终回归（2026-12-16 修复 `ff17981`；2026-12-17 最终 MVP 回归 `04225b2`） |

## 1. 现象

直连 A4/C2 `POST /c2/v1/semantic-query` 时：

- `COUNT customer-order`（带 SO1002 主体/不带主体）→ 200，返回 count=1；
- `LIST customer-order.orders` 带 SO1002 → 200，一行；
- `LIST inventory.inventory.quantity` 带 limit=1 → 200，一行，`has_more=true`；
- `LIST customer-order.quantity`、`COUNT customer-order.quantity` 等不在
  当前配置允许形状中的查询 → **502 `QUERY_TERM_UNSUPPORTED`**。

当前 manifest 只允许一组固定对象/字段/主体，未允许的查询形状在
`c2_http.py` 中落到默认 502；调用方无法从状态码区分“请求形状不支持”
与“Ontop/下游不可用”。

## 2. 复现

```python
# 使用本地真实 A4/C2 委托（脚本见 harness）：
# 在 e2e-20261215/c2_probe.py 中，
# LIST-order-quantity / INVALID-count-field 两个用例
# 均得到 502 {"error":{"code":"QUERY_TERM_UNSUPPORTED"}}。
```

证据：

- `docs/development/artifacts/e2e-20261215/out/c2_probe.json`
- `docs/development/artifacts/e2e-20261215/out/summary.json`

## 3. 影响

- 调用方可能把 502 当成下游不可用而重试，放大错误。
- 文档/测试总纲把 C2 的 COUNT、LIST、字段、subject、分页作为查询形状；
  当前允许形状受 manifest 固定配置限制，未支持形状没有稳定的 4xx 契约。
- 本次真实服务执行使用的 11 个 LIST 形状均返回 200；问题在通用 C2
  查询接口的错误语义与非允许形状支持边界。

## 4. 期望

1. 对“查询项/字段/操作不在当前允许形状”的请求返回 400（或明确一致的
   4xx/错误码），不要落到默认 502；与“下游不可用/超时”分离。
2. 明确并测试允许的 COUNT/LIST/字段/subject/分页形状；若某形状暂不支持，
   返回可识别的 `QUERY_TERM_UNSUPPORTED` 4xx 和允许形状说明（不暴露内部实现）。
3. 增加 C2 形状矩阵回归：成功、空结果、非法形状、越权、下游超时/503。

## 5. 责任划分

| 方 | 责任 |
|---|---|
| A/B/C | C2 查询形状支持与错误码映射、manifest/契约更新、回归 |
| D/E | 依据 C2 4xx/5xx 区分请求错误与下游错误，避免错误重试 |

## 修复记录（2026-12-16）

- 修复：`c2_http.py` 将 `QUERY_TERM_UNSUPPORTED` 和
  `QUERY_SHAPE_UNSUPPORTED` 映射为 HTTP 400，不再落到默认 502；
  `QUERY_DENIED`、`SCOPE_UNENFORCEABLE` 等既有权限映射保持不变。
- 回归：`test_trusted_host.py` 增加非法字段和 COUNT+字段形状断言，校验
  HTTP 400 及对应错误码；真实 `c2_probe.py` 中 `LIST-order-quantity`、
  `INVALID-count-field` 返回 400，允许的 COUNT/LIST 仍返回 200，权限拒绝
  仍为 403。A/B/C 测试 39 passed。
- 证据：`docs/development/artifacts/e2e-20261215/out/fix_verify.json`。

## 最终 MVP 端到端回归（2026-12-17）

- 最终报告：[`docs/development/test-report-mvp-e2e-20261217.html`](../development/test-report-mvp-e2e-20261217.html)；
  原始证据：`docs/development/artifacts/mvp-final-20261217/out/mvpfinal_c2_queries.json`。
- 最终服务执行 11 个 C2 查询全部 HTTP 200、`has_more=false`、mapping revision 2；
  C2 trace 与 D3 回执 call_id 全部对齐；独立 SQL 对账 `match=true`。
- 契约冻结测试通过；非法查询形状的 400 修复回归保留，最终单例未重新构造非法形状。
- 状态：关闭；最终报告步骤 8/9 记录。

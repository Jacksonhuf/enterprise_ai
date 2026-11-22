# 联调 Mock 服务

给下游 SHJ 和上游 HFJ 用的三个 Mock，**不用装我们整套东西**，只要能跑 Python。

| 目录 | 同进程地址（默认） | 独立端口（可选） | 模拟 | 给谁 |
|---|---|---|---|---|
| `mock_c2` | `POST /mock/c2/v1/semantic-query` | 8041 | C2 关系型语义查询 | SHJ 对照实现 |
| `mock_g1` | `POST /mock/g/v1/decide` | 8042 | G1 授权决策（含 obligations） | HFJ 对接 |
| `mock_d` | `POST /mock/d/v1/tasks` | 8043 | D 执行（四种状态都能触发） | HFJ 开发前端 |

## 启动

**默认什么都不用起。** 主服务 `python run.py` 已经把三个 Mock 挂在同一个 8033 端口上，
F/G 直接打 `http://<host>:8033/mock/...` 即可，见上表第一列。

只有在“要跨团队单独部署一份 Mock、不暴露主服务”时，才需要独立起进程（在 `ontoexec/` 根目录下）：

```bash
# C2
PYTHONPATH=. uvicorn join.mock_c2.app:app --port 8041

# G1
PYTHONPATH=. uvicorn join.mock_g1.app:app --port 8042

# D
PYTHONPATH=. uvicorn join.mock_d.app:app --port 8043
```

## 自检

```bash
curl http://127.0.0.1:8041/healthz
curl -X POST http://127.0.0.1:8041/c2/v1/semantic-query \
  -H "Content-Type: application/json" \
  -d '{"query_ir":{"entity_type":"CustomerOrder","filters":[{"property":"orderId","operator":"eq","value":"SO1001"}]},"limit":10}'
```

## mock_d 的四种状态

在 `payload` 里加一个标记即可触发：

```json
{ "task_id":"t1", "capability_type":"RELATIONAL_SEMANTIC_QUERY",
  "target":{"asset_id":"asset:mock"},
  "payload":{ "mock_case":"empty" },
  "correlation_context":{"request_id":"r1"},
  "principal_context":{"user_id":"u1"} }
```

| `mock_case` | 返回 |
|---|---|
| 缺省 / `success` | `SUCCESS` + 一行数据 |
| `empty` | `EMPTY` + 空 rows |
| `failed` | `FAILED` + `ASSET_UNAVAILABLE`（HTTP 404） |
| `denied` | `FAILED` + `AUTHORIZATION_DENIED`（HTTP 403） |

## 注意

这些 Mock 是**开发脚手架**，不是产品代码。验完契约就丢，不要往生产引。

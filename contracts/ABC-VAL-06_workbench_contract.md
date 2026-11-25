# ABC-VAL 内部工作台接口

`/abc-val` 是同一 FastAPI 应用内的单文件页面。专用启动器显式装配，固定监听 `127.0.0.1:18730`。默认应用闭合。浏览器原生 HTTP Basic 使用本机终端设置的操作员口令。固定 Host、回环来源、no-store 和 CSP 生效。POST 另须同源 Origin、`X-ABC-VAL-Request: workbench` 和 JSON，最大 1 KiB。

| 接口 | 输入 | 正常结果 |
| --- | --- | --- |
| `GET /api/abc-val/status` | 可选 `case=vip|key`，默认 vip | B1/A1/A6、A5 正式选择、C2 持久指针、当前激活可用性、三个 A4 级别状态与用时。READY 要求当前确切绑定和一次实际 C2 单跳成功。 |
| `POST /api/abc-val/query` | `{"case":"vip","operation":"chain"}`。固定 case 为 vip、key，operation 为 places、orders、chain、count_orders。 | 单跳返回 RDF 实例 IRI 和调用、范围、配置引用。chain 用两个独立 C2 调用以订单 IRI 关联。COUNT 经 BE-08 执行并独立授权读回后返回实际计数和证据 ID。 |
| `GET /api/abc-val/evidence/{id}` | 32 位小写十六进制 ID、可选 case | 当前运行、本主体的有效 BE-08 证据关联、COUNT、实际授权与配置引用，以及 A4 EXECUTION_CONTEXT 状态、耗时和授权引用。A4 可用性单独投影。 |

请求中的 case 只选择本机操作员已经获准的固定用例。身份、应用及数据范围由后端创建。BE-08 证据的所有者绑定于产生证据的测试主体。证据返回前再次核对正式依赖、BE-08 精确记录和授权。HTTP 访问索引只在当前运行保留每主体最近 64 次，BE-08 权威记录和运行回执持久保留。

未认证为 401，来源或请求防护拒绝为 403，无权与缺失的证据统一为 404，输入非法为 400，超长为 413。配置漂移、无实际运行绑定或组件故障为 503 NOT_READY。status 可以用 200 返回不可用状态。证据和页面不返回端点凭据、访问令牌或真实授权内部范围。

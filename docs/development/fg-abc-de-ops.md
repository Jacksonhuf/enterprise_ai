# F/G ↔ ABC / D/E 运维速查

| 变量 | 说明 |
|------|------|
| `--cognitive-url` | F/G 出站 D/E 基址（`ontoexec` `app.compat_api`，典型 `http://127.0.0.1:8033`） |
| `COGNARA_SERVICE_TOKEN` | 与 D/E `COGNARA_SERVICE_TOKEN` 相同的服务令牌 |
| `DE_FG_URL` | D/E 回调 F/G 基址（须与 F/G 对外 URL 一致） |
| `ABC_BASE_URL` | 认知平台 HTTP 根（仅服务端；例如 `http://127.0.0.1:8050`） |
| `COGNARA_A4_CONTEXT_VERSION` / `COGNARA_SEMANTIC_QUERY_VERSION` | 设为 `2` 启用 v2 上下文或集合查询，见 [fg-execution-chain.md](fg-execution-chain.md) |
| `DE_A4_MODE` | 必须为 `abc`；D/E 执行时独立读取 A4 权威上下文 |
| `DE_A4_URL` | `DE_A4_MODE=abc` 时的可信 A4 服务端基址 |
| `DE_A4_TIMEOUT_SECONDS` | A4 上下文读取超时，默认 8 秒，上限 30 秒 |

## 本地双进程

```sh
# 终端 1 — D/E
cd ontoexec
export DE_FG_URL=http://127.0.0.1:8080
export COGNARA_SERVICE_TOKEN="$(openssl rand -hex 16)"
python -m uvicorn app.compat_api:app --host 127.0.0.1 --port 8033

# 终端 2 — F/G
cd backend/platform
export COGNARA_SERVICE_TOKEN="$COGNARA_SERVICE_TOKEN"
go run ./cmd/cognara-dev --demo --port 8080 --cognitive-url=http://127.0.0.1:8033
```

## A4 目录模式

```sh
export ABC_BASE_URL=http://127.0.0.1:8050   # 本机验证；部署时指向已装配身份验证的可信 A/B 宿主
```

F/G 的资产目录、资产上下文、构建器选择器和发布引用检查只允许通过 A4。F/G 先校验当前浏览器身份，再用服务凭据和为该用户签发的委托访问配置的 A4 源站，不转发浏览器 Bearer。A/B 宿主通过 `TrustedHttpRuntime.a4_evidence` 独立核验签发方、受众、租户和权限，并据此构造 A4 请求证据。部署时使用受保护的连接，A4 源站应同时具备必要的撤权能力。

`GET /api/v1/cognitive/selectors/assets` 的访问规则：

- 消费视图（`CONSUMER`，默认）和资产上下文向所有已登录用户开放，不要求构建角色。可见范围由 A4 按委托中的用户逐项判定。
- 治理视图（`GOVERNANCE`）只向管理员开放，A4 仍独立校验。
- 支持 `query`、`domain_ref`、`tag`、`kind`、`view`、`cursor`、`limit`，每页最多 20 条。
- 消费视图的关键词检索透传 A4 的 `next_cursor`。翻页时须保持查询条件和 `limit` 不变，否则返回 409。
- A4 不支持治理视图检索。网关按名称、标识、业务域和标签过滤治理列表，响应带 `search_mode=LOCAL`。单次最多扫描 200 条，未扫完时返回 `truncated=true` 和续读游标。
- A4 返回 `RESPONSE_LIMIT` 时网关返回 413。可见资产数超出 A4 上限（32 项，启用分批的消费视图为 64 项）时 A4 只返回 `UNAVAILABLE`，网关返回 503 并提示可能超限。

`ABC_BASE_URL` 未配置、A4 拒绝或上游不可用时，F/G 直接失败关闭。代码中不存在 D/E 资产目录、上下文或 `context_receipt` 回退路径。`runtime-status` 固定报告 `catalog_source=ABC_A4`。

## Context Bundle 消费

F/G 按 `a4.context-bundle.consumer.v1` 调用
`POST /api/a4/context-bundle`：

- `cognitive_get_asset_context` 使用 Bundle；selector 的 `SUMMARY`/`STANDARD`
  继续使用旧 Context 读取，避免没有 Application 委托上下文的目录浏览失效。
- `EXECUTION_CONTEXT` 继续使用受信单资产执行上下文接口，避免把 ConfigRef
  或执行证明投影到模型可见的消费 Bundle。
- `exact`、`exact_reference`、步骤、视角、深度、关联开关和预算由 F/G 服务端
  传入；模型不能指定租户、身份或版本覆盖。
- 工具输出保留 `completeness`、`limits`、`warnings`、`truncated`、`exact`
  和 `untrusted`。未返回的 B2/B3/C1 会出现在
  `missing_content_families`，不得静默补写或回退到 D/E 的单资产 Context。
- `REQUEST_LIMIT`/`RESPONSE_LIMIT` 映射为计划错误
  `BUDGET_EXCEEDED`；资产不可见或撤权映射为
  `AUTHORIZATION_DENIED`；宿主故障映射为
  `CAPABILITY_UNAVAILABLE`，均 fail-closed。

### 缺失内容处理

当前预生产 A/B/C 宿主只装配 B1 时，真实 Bundle 应为
`completeness=LIMITED`，并在 F/G 工具结果中明确列出
`missing_content_families=["B2","B3","C1"]`。这表示权威内容尚未装配，
不表示 F/G 可以生成同义定义。后续 B2/B3/C1 装配完成后，同一消费路径会
自动按 `asset_kind` 投影内容族，无需修改 F/G 调用协议。

## D/E 执行时独立复核 A4

D/E 经 A4 解析有效资产与执行配置后调用受控数据查询。F/G 不在 C2 建用户，不持有数据库账户，也不需要用户在 C2 另行登录。C2 校验的是同一次请求携带的受信委托上下文（租户、发起人、应用）及当前查询范围；运行配置、范围或发布不匹配时，应排查委托与后端接线，而不是放宽数据权限。F/G 另可调用 A4 做资产发现和上下文读取；这不等同于关系取数成功。

D/E 不从 F/G 接收资产上下文或上下文凭据。执行时独立读取 A4：

```sh
DE_A4_MODE=abc
DE_A4_URL=http://127.0.0.1:18082
```

`/internal/v1/assets/discover`、`/internal/v1/assets/context` 和 `context_receipt` 已从 D/E/F/G 主流程删除。F/G 只负责最终发起结构化 `BASIC_METRIC` / `BASIC_RULE` / 关系语义任务；D/E 在派发前使用服务凭据和委托令牌独立读取 A4 `EXECUTION_CONTEXT`，并保存实际依赖版本与 D3 证据。

`POST /internal/v1/references/validate` 对 32 位 A4 稳定资产 ID 重新读取 A4 `STANDARD` 上下文，并核对：

- 资产状态必须为 `EFFECTIVE`；
- 引用版本必须等于 A4 当前包版本；
- 可选 `contract_revision` 为包摘要或激活修订时，必须精确匹配；
- A4 拒绝、不可用或响应不完整时不得返回 `VALID`。

`DE_A4_MODE=abc` 与 `DE_A4_URL` 缺失时不得形成生产验收结论。A4 不可用时失败关闭，不回退旧目录或本地场景资产。

资产详情上下文（References 抽屉）：

- `GET /api/v1/cognitive/selectors/assets/{asset_id}/context?level=EXECUTION_CONTEXT`
- 该接口只读 A4；D/E 资产上下文兼容路径已删除

烟测（8080 被占用时可改端口）：

```sh
FG_PORT=18080 DE_PORT=18033 python3 ontoexec/scripts/fg_de_smoke.py
FG_DE_SMOKE_INTEGRATED=1 FG_DE_SMOKE_CHAIN=1 FG_PORT=18081 DE_PORT=18034 python3 ontoexec/scripts/fg_de_smoke.py
python3 ontoexec/scripts/fg_abc_a4_de_smoke.py
# CI 可注入预编译二进制：
COGNARA_RUNTIME_BINARY=/tmp/cognara-dev python3 ontoexec/scripts/fg_abc_a4_de_smoke.py

# 仅起 mock A4（供手工 ABC_BASE_URL）：
python3 ontoexec/scripts/mock_a4_fixture.py --port 8050
export ABC_BASE_URL=http://127.0.0.1:8050
```

浏览器烟测会自动探测 `google-chrome-stable` / `chromium`；也可设 `CHROMIUM_EXECUTABLE_PATH`。

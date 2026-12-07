# F/G ↔ ABC / D/E 运维速查

| 变量 | 说明 |
|------|------|
| `--cognitive-url` | F/G 出站 D/E 基址（`ontoexec` `app.compat_api`，典型 `http://127.0.0.1:8033`） |
| `COGNARA_SERVICE_TOKEN` | 与 D/E `COGNARA_SERVICE_TOKEN` 相同的服务令牌 |
| `DE_FG_URL` | D/E 回调 F/G 基址（须与 F/G 对外 URL 一致） |
| `FG_CATALOG_MODE` | `abc`（默认目标路径，BE-09 A4 HTTP）或显式 `bridge`（仅 D/E 兼容回归/回滚） |
| `ABC_BASE_URL` | 认知平台 HTTP 根（仅服务端；例如 `http://127.0.0.1:8050`） |
| `DE_A4_MODE` | D/E 资产上下文来源：`legacy`（默认）或 `abc` |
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

## A4 目录模式（目标路径）

```sh
export FG_CATALOG_MODE=abc
export ABC_BASE_URL=http://127.0.0.1:8050   # 本机验证；部署时指向已装配身份验证的可信 A/B 宿主
```

在 `abc` 模式下，F/G 先校验当前浏览器身份及构建角色，再把同一 Bearer 凭据转交配置的 A4 源站。A/B 宿主通过 `TrustedHttpRuntime.a4_evidence` 独立核验签发方、受众、租户和权限，并据此构造 A4 请求证据。部署时使用受保护的连接，A4 源站应同时具备必要的撤权能力。

`FG_CATALOG_MODE` 未配置时按 `abc` 处理。`abc` 模式使用 A4 权威目录，拒绝、游标过期和上游不可用分别投影为现有错误信封。失败时需重试 A4，不得静默回退 D/E。验证环境如需 D/E 目录，必须显式设置 `FG_CATALOG_MODE=bridge`；该模式仅用于兼容回归和回滚，不是目标架构验收路径。两种来源的游标分别处理。界面通过 `GET /api/v1/cognitive/runtime-status` 的 `catalog_source` 区分 `ABC_A4` 与 `DE_BRIDGE`，后者显示兼容路径警告。

## Context Bundle 消费

F/G 在 `abc` 模式下按 `a4.context-bundle.consumer.v1` 调用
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

## D/E A4 上下文与发布引用

D/E 默认继续使用原 F/G 验证目录。需要验证 A4 稳定资产时，显式配置：

```sh
DE_A4_MODE=abc
DE_A4_URL=http://127.0.0.1:18082
```

`POST /internal/v1/assets/context` 会把“服务凭据 + F/G 委托令牌”原样传给 A4，不使用客户端自报身份。成功响应投影为冻结的 `AssetContextResponse`，`resolved_version` 使用 A4 返回的实际包版本，不再固定为 `v1`。

`POST /internal/v1/references/validate` 对 32 位 A4 稳定资产 ID 重新读取 A4 `STANDARD` 上下文，并核对：

- 资产状态必须为 `EFFECTIVE`；
- 引用版本必须等于 A4 当前包版本；
- 可选 `contract_revision` 为包摘要或激活修订时，必须精确匹配；
- A4 拒绝、不可用或响应不完整时不得返回 `VALID`。

保留旧 F/G 场景资产、服务引用和 `DE_A4_MODE=legacy` 回归。A4 不可用时失败关闭，不回退旧目录。

资产详情上下文（References 抽屉）：

- `GET /api/v1/cognitive/selectors/assets/{asset_id}/context?level=EXECUTION_CONTEXT`
- `FG_CATALOG_MODE=abc` 或未配置时读 A4；只有显式 `FG_CATALOG_MODE=bridge` 才读 D/E `POST /internal/v1/assets/context`

烟测（8080 被占用时可改端口）：

```sh
FG_PORT=18080 DE_PORT=18033 python3 ontoexec/scripts/fg_de_smoke.py
FG_DE_SMOKE_INTEGRATED=1 FG_DE_SMOKE_CHAIN=1 FG_PORT=18081 DE_PORT=18034 python3 ontoexec/scripts/fg_de_smoke.py
python3 ontoexec/scripts/fg_abc_a4_de_smoke.py
# CI 可注入预编译二进制：
COGNARA_RUNTIME_BINARY=/tmp/cognara-dev python3 ontoexec/scripts/fg_abc_a4_de_smoke.py

# 仅起 mock A4（供手工 ABC_BASE_URL）：
python3 ontoexec/scripts/mock_a4_fixture.py --port 8050
export FG_CATALOG_MODE=abc ABC_BASE_URL=http://127.0.0.1:8050
```

浏览器烟测会自动探测 `google-chrome-stable` / `chromium`；也可设 `CHROMIUM_EXECUTABLE_PATH`。

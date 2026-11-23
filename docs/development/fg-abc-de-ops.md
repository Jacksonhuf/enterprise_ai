# F/G ↔ ABC / D/E 运维速查

| 变量 | 说明 |
|------|------|
| `--cognitive-url` | F/G 出站 D/E 基址（`ontoexec` `app.fg_api`，典型 `http://127.0.0.1:8033`） |
| `COGNARA_SERVICE_TOKEN` | 与 D/E `COGNARA_SERVICE_TOKEN` 相同的服务令牌 |
| `DE_FG_URL` | D/E 回调 F/G 基址（须与 F/G 对外 URL 一致） |
| `FG_CATALOG_MODE` | `bridge`（默认，经 D/E discover）或 `abc`（BE-09 A4 HTTP） |
| `ABC_BASE_URL` | 认知平台 HTTP 根（仅服务端；例如 `http://127.0.0.1:8050`） |

## 本地双进程

```sh
# 终端 1 — D/E
cd ontoexec
export DE_FG_URL=http://127.0.0.1:8080
export COGNARA_SERVICE_TOKEN="$(openssl rand -hex 16)"
python -m uvicorn app.fg_api:app --host 127.0.0.1 --port 8033

# 终端 2 — F/G
cd backend/platform
export COGNARA_SERVICE_TOKEN="$COGNARA_SERVICE_TOKEN"
go run ./cmd/cognara-dev --demo --port 8080 --cognitive-url=http://127.0.0.1:8033
```

## A4 目录模式（可选）

```sh
export FG_CATALOG_MODE=abc
export ABC_BASE_URL=http://127.0.0.1:8050   # cognitive_platform main
```

ABC 不可用时会自动回退到 D/E discover。界面通过 `GET /api/v1/cognitive/runtime-status` 的 `catalog_source` 展示当前来源。
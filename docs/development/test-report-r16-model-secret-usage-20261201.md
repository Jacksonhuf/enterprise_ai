# R16 模型凭据轮换、用量未知语义与故障分类验收报告（2026-12-01）

## 1. 范围与目标

对应 `docs/development/remaining-work-and-delivery-plan.md` 中的 **P0 `R16`（真实模型与秘密配置验收）** 在 F/G 平台侧可闭环完成的能力与回归验证：

1. **凭据引用与零重启轮换**：
   - `ModelConfig` 支持可选 `previous_api_key_env`（401 轮换宽限回退，仅 401 触发单次回退，不对 403/429/5xx 重试）、`api_key_file_env`（指向挂载秘密文件，每次请求实时读取并裁剪换行，超过 4 KiB 拒绝并视作缺凭据）、`test_timeout_seconds`（1..120s，默认 15s）及 `include_stream_usage`（透传 `stream_options.include_usage`）；严格 JSON `DisallowUnknownFields` 保持不变。
   - 凭据空缺或越界文件直接以 `MISSING_CREDENTIAL` 失败，**零外发 HTTP 调用**。
2. **供应商用量显式语义（`REPORTED` vs `UNKNOWN`）**：
   - 新增 `ProviderUsage`（`status: "REPORTED" | "UNKNOWN"`，缺失时 token 计数指针保持 `nil` 不伪造 `0`）。
   - `Registry.TestWithResult` 与 `POST /api/v1/cognitive/models/{id}/test` 返回 `usage`，并在 `GET /api/v1/cognitive/models` 的 `ModelView.usage_status` 反映最近探测状态。
   - `Engine.Run` 在多轮流式执行中汇总 `Result.ModelUsage`；仅当全部已完成模型轮次均返回用量时标记 `REPORTED` 并求和，任一轮缺失即显式标记 `UNKNOWN`。
3. **连接/流式/取消/超时/限流/失败分类与秘密零泄露**：
   - 新增 `ModelError` / `ClassifyModelError` / `RedactSecrets`，对 `429`（含 `Retry-After`）、超时（`TIMEOUT`）、取消（`CANCELED`）、鉴权失败（`AUTH_FAILED`）、上游不可用（`UPSTREAM_UNAVAILABLE`）、空响应（`EMPTY_RESPONSE`）和流中断（`STREAM_INTERRUPTED`）做结构化分类，不携带原始上游响应体或秘密。
   - 流式错误事件（SSE `error` chunk）经 `managedChat` 脱敏重写后再转发，即使恶意/异常上游在错误体或 SSE 错误事件中回显 API Key，也不会泄露至前端响应、错误字符串或审计/异常表。
   - `POST /api/v1/cognitive/models/{id}/test` 与 `POST /api/v1/agent-chat/{session_id}` 映射：`429` 透传 `Retry-After` 返回 HTTP `429`（`CAPABILITY_UNAVAILABLE`），超时返回 `504`（`EXECUTION_TIMEOUT`），取消返回 `409`（`EXECUTION_TIMEOUT`），其余失败保持 `503`（`CAPABILITY_UNAVAILABLE`）。

## 2. 修改文件清单（仅限 F/G）

- `backend/platform/internal/platform/adapters/runtime/model_observability.go`
- `backend/platform/internal/platform/adapters/runtime/registry.go`
- `backend/platform/internal/platform/adapters/runtime/engine.go`
- `backend/platform/internal/platform/api/models.go`
- `backend/platform/internal/platform/api/chat.go`
- `backend/platform/internal/platform/adapters/runtime/r16_model_secret_usage_test.go`
- `backend/platform/internal/platform/api/r16_models_api_test.go`

## 3. 自动化验证结果（2026-12-01 UTC+8）

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| 静态检查 | `go vet -tags=nomsgpack ./internal/platform/adapters/runtime/... ./internal/platform/api/...` | 新增/改动代码 **0 warning**（仅存 5 条既有基线告警） |
| 平台构建 | `go build -tags=nomsgpack ./cmd/cognara-dev` | **PASS** |
| R16 运行时回环竞态测试 | `go test -v -race -count=1 -tags=nomsgpack ./internal/platform/adapters/runtime -run TestR16` | **PASS**（5 组测试 / 6 个子用例全通过，2.71s） |
| R16 HTTP API 闭环竞态测试 | `go test -v -race -count=1 -tags=nomsgpack ./internal/platform/api -run TestR16` | **PASS**（2 组测试全通过，6.07s） |
| 平台全量竞态回归 | `go test -race -count=1 -tags=nomsgpack ./internal/platform/...` | **PASS**（全部 7 个带测试包通过，58.4s） |

### 覆盖的核心验收场景

1. **配置校验与秘密文件轮换**：拒绝无凭据引用、重复/非法 env 标识、越界超时及未知明文 `api_key` 字段；磁盘秘密文件热轮换（v1→v2）免重启生效；超 4 KiB 秘密文件触发 `MISSING_CREDENTIAL` 且零外发调用。
2. **401 宽限回退与零泄露**：主密钥 401（上游回显主密钥）自动单次回退至 `previous_api_key_env` 成功；双密钥 401 时响应体、错误字符串、审计和异常持久化状态均无秘密泄露。
3. **供应商用量语义**：连接测试与两轮流式 ReAct 均覆盖“全部上报→`REPORTED` 精确求和”与“部分/全部缺失→显式 `UNKNOWN`（无 `prompt_tokens`/`total_tokens` 伪造零值）”。
4. **限流/超时/流中取消**：`429`（含 `Retry-After`）不触发备用密钥重试、不泄露回显秘密且不产生业务用量；超时映射 `504 EXECUTION_TIMEOUT`；流中客户端取消在 <3s 内退出、不派发下游工具、释放 `ActiveTurnID` 锁且不写入业务用量；SSE 错误事件回显秘密被擦除。

## 4. 外部联调边界说明

本机 VM 无外网商业模型真实 API Key；上述测试已通过真实本机 loopback TCP HTTP/SSE 协议闭环验证平台侧凭据轮换、流式/取消/超时/限流/故障分类、秘密零泄露与 `REPORTED`/`UNKNOWN` 用量语义。配置真实商业模型端点与凭据后的外网质量/计费核对仍需在具备真实外部模型凭据的环境执行一次冒烟。

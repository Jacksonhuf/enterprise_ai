# ISSUE-016 · F/G 配置期 A4 上下文详情 8s 超时导致 B1 资产详情 503

| 项 | 内容 |
|---|---|
| 收件人 | **F/G 责任人** |
| 提出方 | D/E 联调测试组 |
| 日期 | 2026-12-16 |
| 类型 | 缺陷 |
| 严重度 | 高：配置期资产详情是目标路径，B1 模型是当前验收应用唯一资产，当前在 BFF 侧稳定超时 |
| 状态 | 已修复并最终回归（2026-12-16 修复 `ff17981`；2026-12-17 最终 MVP 回归 `04225b2`） |

## 1. 现象

本地真实栈中，F/G BFF 通过 A4 读取 B1 模型
`7877fb757aed4d6dadbe9abf149e5329` 的 `EXECUTION_CONTEXT` 时返回
HTTP 503，耗时约 8.2s；同一资产用真实 A4 凭据直连 A4 可返回 HTTP 200，
耗时约 7.6–9.1s。F/G BFF 的 A4 客户端在
`backend/platform/internal/platform/connectors/abc/client.go` 中固定使用
`http.Client{Timeout: 8 * time.Second}`，与 A4 的上下文预算（本地 15s）
和 D/E 的 A4 超时（18s）不一致。

实际 BFF 返回：

```json
{
  "error": {
    "code": "CAPABILITY_UNAVAILABLE",
    "message": "A4 资产目录暂不可用，请重试",
    "retryable": false
  }
}
```

浏览器资产目录（demo-admin）“查看详情”同样显示“A4 资产目录暂不可用，
请重试”。截图：`docs/development/artifacts/e2e-20261215/ui/catalog-detail.png`。

对照证据：

| 路径 | 结果 | 耗时 |
|---|---|---|
| F/G BFF `GET /api/v1/cognitive/selectors/assets/7877.../context?level=EXECUTION_CONTEXT` | 503 `CAPABILITY_UNAVAILABLE` | 约 8194ms |
| 直连 A4 同请求（真实 WeKnora-local 用户凭据） | 200 | 7625–9070ms |
| D/E 调用 A4 同资产 `EXECUTION_CONTEXT` | 200，后续服务执行成功 | 约 6.9–7.3s（单次） |
| F/G 运行时 `POST /api/a4/context-bundle`（测试应用，16s 客户端超时） | 200 | 约 0.6s（该接口返回 bundle，不走执行上下文解析） |

## 2. 复现

前提：本地 A4 `127.0.0.1:18082`、BFF `127.0.0.1:8080` 已运行，当前
demo-admin 对 B1 资产有 A4 授权。

```powershell
# F/G 配置期上下文（预期 200；实际 503，约 8s）
curl.exe -H "Authorization: Bearer demo-admin" ^
  "http://127.0.0.1:8080/api/v1/cognitive/selectors/assets/7877fb757aed4d6dadbe9abf149e5329/context?level=EXECUTION_CONTEXT"

# 直连 A4 对照（脚本只从本机 WeKnora 本地库取短期凭据，不输出凭据）
wsl -u root -e /opt/abc/venv/bin/python ^
  "/mnt/d/XXY/AI大模型/TOB多智能体/代码相关/联调harness/e2e-20261215/a4_context_latency2.py"
```

完整证据：

- `docs/development/artifacts/e2e-20261215/out/config_probe.json`
- `docs/development/artifacts/e2e-20261215/out/summary.json`
- `docs/development/artifacts/e2e-20261215/ui/catalog-detail.txt`

## 3. 影响

- 配置期管理员在资产目录点开 B1 模型详情时无法看到执行上下文和就绪状态，
  只能看到目录发现结果；目录可发现与可执行评估被割裂。
- 这是超时阈值与 A4 真实上下文耗时贴边造成的稳定性问题，不是权限拒绝：
  A4 直连 200，BFF 侧 8s 后先返回 503。
- 运行时主链目前走 D/E 的 A4 调用（18s）和 F/G 的 context-bundle
  （16s），因此本次 350/400 对话仍能成功；问题集中在 F/G 配置期
  selectors 上下文和后续新增的 A4 直连调用。
- `A4 上下文预算 15s / D/E 18s / BFF 8s` 的阈值不一致会把可恢复的慢请求
  变成用户可见失败。

## 4. 期望

1. F/G 将 A4 context 客户端超时与本机 A4 预算对齐（至少覆盖 15s 预算，
   建议与 D/E 的 18s 一致），并在超时前后记录可关联的 trace，避免把
   A4 慢响应误判为“目录暂不可用”。
2. A/B/C 侧评估 B1 `EXECUTION_CONTEXT` 的约 8–9s 耗时来源（执行引用、
   依赖校验），提供可复用的缓存或已校验引用，降低配置期详情延迟。
3. 增加回归：BFF 配置期 B1 `EXECUTION_CONTEXT` 在 A4 预算内返回 200；
   超时错误与资产不存在/无权限必须返回不同错误码。

## 5. 责任划分

| 方 | 责任 |
|---|---|
| F/G | BFF A4 客户端超时与错误映射；配置期详情 UI 回归 |
| A/B/C | B1 执行上下文生成耗时评估；预算/缓存/引用预校验 |

## 修复记录（2026-12-16）

- 修复：F/G A4 客户端默认超时由 `8s` 调整为 `20s`，覆盖 A4 的 15s
  上下文预算，并与 D/E 的 18s 超时保持余量；资产不存在、无权限与
  下游超时继续使用各自现有错误码。
- 回归：新增 Go 回归 `TestDefaultA4ClientTimeoutCoversExecutionContextBudget`；
  本地真实栈 BFF 配置期 B1 `EXECUTION_CONTEXT` 实测 HTTP 200、耗时
  9932ms（修复前约 8.2s 返回 503）；Go 的 `connectors/abc`、
  `adapters/runtime`、`api` 包测试通过。
- 证据：`docs/development/artifacts/e2e-20261215/out/fix_verify.json`。

## 最终 MVP 端到端回归（2026-12-17）

- 最终报告：[`docs/development/test-report-mvp-e2e-20261217.html`](../development/test-report-mvp-e2e-20261217.html)；
  原始证据：`docs/development/artifacts/mvp-final-20261217/`。
- 最终单例运行期 A4 访问日志：`1 × context-bundle 200`、`2 × EXECUTION_CONTEXT 200`；
  D/E 两次运行期 A4 调用耗时 6,586 ms / 6,863 ms，均返回 `COMPATIBLE`；未复现 503。
- 说明：本轮最终单例验证的是运行期 context-bundle 与 D/E EXECUTION_CONTEXT；
  配置期 selector 详情的原修复与证据保留，但未在本次单例内重复执行。
- 状态：关闭；issue 记录与最终报告一致。

# #432 预生产切流前探活（只读）

- 时间：2026-12-11 22:39 Asia/Shanghai（UTC 14:39）
- 目标：`https://app.bennusoar.com`
- 性质：**只读探活**，未改反代、未启停 unit、未切流

## 结果摘要

| 检查项 | 结果 |
|---|---|
| 前端 `/` `/login` | **200**；标题/描述为 Cognara |
| AuthKit 公开配置 `/api/v1/authkit/config` | **200**；`enabled=true`，`provider_name=Cognara 企业身份` |
| Cognara 登录模式 `/api/v1/cognitive/auth-mode` | **200**；`shared_sso`，`demo_identities_enabled=false`，`sso_login_url=/api/v1/authkit/oidc/start` |
| AuthKit 启动 `/api/v1/authkit/oidc/start` | **302** → `https://idp.bennusoar.com/realms/cognara/...` |
| 未鉴权业务 API（sessions / runtime-status） | **401**（符合默认拒绝） |

相对 2026-12-10 探活：SSO URL 与 AuthKit 公开发现已就绪；浏览器可点企业登录。

## 切流仍未做（需变更窗口）

1. 确认现网 F/G 进程是否已是 `cognara-server`（`cognara_standalone`），还是水合 `cmd/server`
2. 并行拉起备用端口上的 `cognara-server`，对比 `auth-mode` / 会话 / 提问
3. Tunnel 或反代 `/api` 切到新监听；保留旧 unit 回滚
4. A/B/C 侧 `weknora_preprod_host` **暂勿下线**（仍服务 `weknora-local` A4）

原始 curl 输出：`/opt/cursor/artifacts/phase4-preprod-probe.log`（本机 Agent 产物，不入库）。

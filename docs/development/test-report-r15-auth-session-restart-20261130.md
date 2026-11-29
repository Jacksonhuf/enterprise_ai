# R15 正式宿主 Auth/Session 重启持久化（2026-11-30）

## 目的

在固定 WeKnora 正式 `cmd/server` 上验证本地账号、租户、SessionService 和 SQLite
持久化主链，补足此前只验证健康检查和 401 路由存在的缺口。

## 环境

- WSL Linux 正式 `cmd/server`；
- `DB_DRIVER=sqlite`，临时数据库；
- `GIN_MODE=release`；
- 本地临时 JWT、AES、Signing Key；
- 不使用外部模型、DocReader、Redis、A/B/C 或生产身份。

## 主链

```text
POST /api/v1/auth/register  → 201
POST /api/v1/auth/login     → 200 + JWT
POST /api/v1/sessions       → 201
GET  /api/v1/sessions/{id}  → 200
```

创建 Session：

```text
session_id=37dd6764-b9f9-41c1-8831-1d6b362c3b69
title=R15 persistence gate
```

停止正式服务后使用同一 SQLite 数据库重启：

```text
POST /api/v1/auth/login     → 200
GET  /api/v1/sessions/{id}  → 200
title=R15 persistence gate
```

服务重启后原 Session ID、标题与租户归属保持可读，证明正式 Auth、Tenant、
SessionService、Router 与持久化层主链已接通。

## Session 归属隔离

使用同一数据库注册第二个用户并分别登录：

```text
用户1读取自己的Session       → 200
用户2读取用户1的同一Session  → 404 session not found
```

响应体不泄露 Session 内容；ownership 检查在业务读取前失败关闭。

## 安全性

- 临时 JWT/AES/Signing Key 仅用于隔离测试；
- 测试账号只存在于操作系统临时目录；
- 未输出密码、JWT 或密钥；
- 测试结束后停止服务；
- 没有将 SQLite 或本地账号描述为生产数据。

## 边界

- 仍是 SQLite 单实例，不是生产 MySQL/PostgreSQL 或 R20 多实例；
- 使用本地账号，不是共享生产 SSO/JWT；
- 用户归属隔离只验证本地JWT与Session ownership，不替代生产身份撤销/轮换；
- 未验证真实消息/模型执行、A/B/C、MCP、TLS、SLO 或联合 UAT；
- R15 保持开发中。

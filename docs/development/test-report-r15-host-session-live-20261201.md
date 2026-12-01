# R15 正式宿主 Session Live Smoke（2026-12-01）

## 执行环境

- 固定 WeKnora 上游 revision；
- Go 1.26.0 / Linux amd64；
- `GIN_MODE=release`；
- 临时 SQLite 数据库；
- `cmd/server` 由当前固定源码重新编译。

## 验证

```text
make check-host-compile
  internal/container          PASS
  internal/handler/session    PASS
  cmd/server                  PASS

make check-host-session
  internal/handler/session            ok 5.962s
  internal/application/service        ok 22.557s

check-weknora-host-session.py
  OK: formal host Auth/Session restart persistence and ownership passed
```

Live smoke 启动真实正式宿主后验证：

- `/health` 就绪；
- release 模式日志报告正数已挂载路由；
- 注册、登录、Session 创建与读取；
- 重启后 Session 标题和所有权保持；
- 未认证 Session 请求由认证链拒绝。

## 边界

- 使用临时 SQLite，不是生产 MySQL；
- 未完成正式 Container 替换、真实 SSO、消息/路由完整业务联调、TLS、多实例或联合 UAT；
- R15 保持开发中，不把宿主编译/单机 live smoke 等同于生产接入完成。

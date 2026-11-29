# R15 可重复正式宿主 Session 冒烟（2026-11-30）

## 目的

把此前手工执行的正式 `cmd/server` Auth/Session 主链固化为仓库内可重复测试，
避免 R15 证据只存在于临时命令和人工记录中。

## 实现

新增：

```text
scripts/check-weknora-host-session.py
make check-host-session-live COGNARA_HOST_BINARY=<built cmd/server>
```

脚本使用独立临时目录和动态回环端口，执行：

1. 以临时 SQLite 启动固定版本正式 `cmd/server`；
2. 注册并登录两个本地用户；
3. 用户 1 创建 Session 并读取，确认 Session 列表包含该记录；
4. 用户 1 更新 Session 标题并立即读回；
5. 用户 1 调用消息加载接口，确认空会话返回空列表；
6. 验证用户 2 读取同一 Session、消息加载返回 404，且 Session 列表不可见；
7. 停止服务后使用同一 SQLite 重启；
8. 用户 1 重新登录并读取原 Session，验证更新后的标题保持不变；
9. 用户 2 尝试删除该 Session 返回 404，用户 1 仍可读取；
10. 用户 1 删除 Session，再次读取返回 404；
11. 再次停止并使用同一 SQLite 重启，重新登录后原 Session 仍为 404；
12. 每次启动从 release 日志确认正式宿主报告正数路由数；
13. 无论成功或失败均停止子进程并清理临时目录。

脚本不输出密码、JWT、AES 或签名密钥。

## 验证

```text
python3 scripts/check-weknora-host-session.py /tmp/cognara-server-smoke
→ OK: formal host Auth/Session restart persistence and ownership passed

make check-host-session-live COGNARA_HOST_BINARY=/tmp/cognara-server-smoke
→ import-source: pinned source available
→ OK: formal host Auth/Session restart persistence and ownership passed
```

本次新增验证覆盖：

```text
owner session list contains created session
owner renames session and reads updated title
owner message load returns empty list
other user session read/message load returns 404
other user session list omits owner session
restart persistence retains updated title
other user delete returns 404 and cannot damage owner Session
owner deletes session and subsequent read returns 404
deleted session remains 404 after another restart
release startup reports a positive mounted route count
```

静态检查：

```text
Ruff: passed
py_compile: passed
```

## 边界

- 目标为可选的本地/预发布门禁，默认CI仍使用既有Session单元测试；
- 需要自行构建带CGO的固定版本`cmd/server`；
- 使用SQLite和本地账号，不是生产MySQL/PostgreSQL或共享SSO；
- 不覆盖真实模型、A/B/C、TLS、多实例、SLO或联合UAT；
- R15保持开发中。

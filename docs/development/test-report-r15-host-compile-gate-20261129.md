# R15 上游宿主编译门禁（2026-11-29）

## 目标

验证固定版本 WeKnora 正式 Container、Session handler 与 `cmd/server` 在已水合源码中
可以编译，并把这一兼容性检查变成可重复门禁。该检查只证明源码与依赖闭包可编译，
不启动生产服务器，也不证明正式 Session/Runtime 已完成产品装配。

## 实现

新增 Make 目标：

```bash
make check-host-compile
make check-host-session
```

目标先执行固定提交的 `scripts/import-source.py`，随后在
`backend/platform` 执行：

```bash
go test -tags=nomsgpack -run '^$' \
  ./internal/container ./internal/handler/session ./cmd/server
```

使用 `-run '^$'` 只编译包和测试二进制，不启动依赖真实数据库/外部服务的主程序。

`check-host-session` 进一步运行：

- `internal/handler/session` 完整测试集。
- `internal/application/service` 中 `Session` 匹配的 174 个测试。

两者继续使用测试桩/临时存储，不启动正式 Container、生产数据库或外部模型。

## 验证

| 检查 | 结果 |
|---|---|
| 固定源码水合 | 已存在，`cbdcebabf48c5ee2d6868b370326aa8341703f62` |
| Go 工具链 | Linux Go 1.27.4，官方 SHA-256 校验 |
| CGO | 启用，使用 WSL GCC 13.3 |
| `internal/container` | 编译通过 |
| `internal/handler/session` | 编译通过 |
| `cmd/server` | 编译通过 |
| Session handler 完整测试 | 通过，498 tests / 0 failed |
| SessionService 专项测试 | 通过，174 tests，22.044–23.536s |

## 结论与边界

R15 从“待开发”推进为“开发中”：正式上游宿主组件已证明可以编译，Session handler
完整测试与 SessionService 专项测试通过，但仍没有把
`cognara-dev` 替换成正式 Container，也没有完成正式 SessionService、消息/路由装配、
生产配置、真实身份和 MySQL 联调。不得据此声称 R15 已完成或生产可用。

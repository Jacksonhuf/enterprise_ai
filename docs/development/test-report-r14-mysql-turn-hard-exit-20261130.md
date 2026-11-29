# R14 MySQL Turn 硬退出恢复（2026-11-30）

## 目的

R14 已有真实 D/E 的 Go 进程 SIGKILL 恢复测试，但只覆盖 JSON 与 SQLite。
本轮把同一故障矩阵扩展到隔离 MySQL schema9，验证关系表持久化的 Turn、服务回执、
消息和 usage 在进程被强制终止后可由新进程继续恢复，且不重复副作用。

## 测试实现

- `openHardExitStore` 增加 `mysql` 分支；
- MySQL 子测试使用独立随机 schema9 数据库；
- 仅当 `COGNARA_REQUIRE_MYSQL_TESTS=1` 时加入 MySQL 阶段，环境缺失不会静默冒充；
- 恢复后状态使用完整 `Store.Read()` 核对审计，避免关系后端 operational 读取
  按设计省略历史审计造成假失败；
- D/E 测试 helper 在启动 uvicorn 前显式执行 `python -m app.init_db`；
- helper 健康检查现在必须实际成功，超时会终止进程并输出 D/E 日志，不再在
  子进程已退出时继续返回无效 URL。

## 真实组件验证

环境：

- Docker Desktop 隔离 MySQL 8.4.13；
- WSL Go 1.27.4/CGO；
- ontoexec 真实 `app.fg_api`，`rules` 下游；
- WSL 临时 Python 依赖目录，不写入仓库或生产环境。

完整硬退出矩阵：

```text
TestTurnSIGKILLRecoveryAgainstRealDE                  PASS 74.25s
  json/after_provider                                PASS 4.76s
  json/before_provider                               PASS 3.88s
  sqlite/after_provider                              PASS 4.51s
  sqlite/before_provider                             PASS 4.46s
  mysql/after_provider                               PASS 29.49s
  mysql/before_provider                              PASS 27.14s
package result                                       PASS 75.271s
```

覆盖语义：

- D/E 完成后 Go 进程 SIGKILL，重启只查询原执行并恢复原 message/turn；
- 恢复的完成结果可继续通过 SSE 重放，不重新调用模型或业务；
- success audit 与 usage 均不重复；
- D/E 完成前 SIGKILL，重启不会把未知执行伪造成成功，也不会盲重放有副作用调用；
- 非 owner 的恢复请求返回 404。

既有 D/E 抽查：

```text
TestFGDESO1002ReleaseChatEvidenceChain                PASS 2.59s
TestFGDECognitiveUnreachableBlocksReleaseAndChat      PASS 1.75s
package result                                        PASS 5.237s
```

无 MySQL 与 race：

```text
internal/platform/api          PASS 33.377s
internal/platform/api -race    PASS 71.325s
```

## 边界

- 仅覆盖隔离 Docker 单实例 MySQL、同主机新进程重启，不是生产多实例原子恢复；
- SIGKILL 作用于 F/G Go 测试宿主，D/E 为真实本地进程；
- 未验证真实远端强制中止、生产网络/TLS、生产身份、A/B/C、商业模型、SLO 或联合 UAT；
- R14 继续保持开发中。

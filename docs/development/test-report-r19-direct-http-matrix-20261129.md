# R19 直接执行 HTTP 故障矩阵测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮补齐D/E直接`POST /internal/v1/executions`的HTTP故障矩阵，修改限专项测试
及开发文档。请求Profile、D执行控制、幂等摘要和执行日志格式未改变。

依据：

- R19异常、超时和不重复派发要求。
- R14直接执行可信日志与UNCERTAIN保护。
- `docs/development/fg-ae-contracts.md`的D/E错误码与HTTP状态映射。

## 2. 测试行为

- 当前资源授权拒绝：HTTP 403 `AUTHORIZATION_DENIED`，D未调用，执行日志不创建。
- D抛出资源限制：HTTP 429 `RESOURCE_LIMIT_EXCEEDED`。
- D抛出执行错误：HTTP 502 `EXECUTION_ERROR`。
- D抛出执行超时：HTTP 504 `EXECUTION_TIMEOUT`。
- 上述执行期错误均在派发前持久认领，因此保持UNCERTAIN而不是伪报未执行。
- 同幂等键立即重试返回409 `VERSION_INCOMPATIBLE`，
  `safe_to_resubmit_same_key=false`，D调用次数仍为1。

## 3. 实现与验证

新增2个unittest方法：

- 授权拒绝无日志、无D副作用。
- 429/502/504映射及UNCERTAIN同键阻止重复派发。

专项命令：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_direct_execution_contract
```

结果：5项通过。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 4. 边界与后续

- 本批使用确定性的D异常注入和TestClient，不替代真实C2/G1、双后端进程、
  网络超时或真实业务数据验收。
- 429/502/504不证明远端没有产生副作用；UNCERTAIN与禁止换键重提保持。
- pytest风格SIGKILL/重启矩阵未执行；本机无Go工具链。
- R19整体继续保持开发中。

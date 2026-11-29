# R21 取消状态健康失败关闭测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将D/E取消幂等记录、取消意图和协作中止信号纳入`/healthz`只读判断，修改限
`ontoexec/app/fg_api.py`、`ontoexec/app/fg_cancel.py`、
`ontoexec/app/fg_cancel_intent.py`、`ontoexec/app/fg_abort_signal.py`、
健康测试及开发文档。

依据：

- R21健康/就绪、配置与可观测性要求。
- R14取消、恢复提示和协作中止边界。
- `docs/development/fg-ae-contracts.md`的失败关闭与输出保护原则。

## 2. 修复问题

三个取消状态文件此前只做JSON解析，不校验根节点和记录结构。运行期间损坏后，
取消重放、恢复提示或中止检查可能异常，而`/healthz`仍返回UP。

## 3. 实现

- 取消幂等记录：根节点和每条记录必须为对象；记录中的`body`如存在必须为对象。
- 取消意图：根节点和每条记录必须为对象。
- 协作中止信号：根节点必须为对象，每个信号值必须为布尔。
- `/healthz`新增：
  - `cancel_request_store_status`
  - `cancel_intent_store_status`
  - `abort_signal_store_status`
- 任一状态为`UNAVAILABLE`时返回HTTP 503、`status=DEGRADED`。
- 健康探针不修复、重写或迁移文件，不返回路径、记录主体、凭据或原始异常。
- 取消协议、幂等键命名空间、恢复提示和远端中止语义不变。

## 4. 验证

专项及受影响组合：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_health_outbox_unittest tests.test_fg_cancel_idempotent tests.test_fg_cancel_intent_lookup tests.test_fg_cancel_intent_unknown tests.test_fg_async_abort tests.test_fg_runtime_lock
```

结果：20项通过。新增1个测试方法，覆盖三类状态文件各2种非法结构，共6种损坏
内容；原始字节保持不变，响应不包含注入的私有标记。

完整非pytest回归：

55个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`183/183` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批是本地JSON单进程验证状态健康检查，不替代真实MySQL、多实例、
  备份恢复、生产告警或SLO验收。
- 健康接口只证明当前读取时可解析，不推断取消已送达、远端已中止或可安全重试。
- 两次读取之间文件变化仍可能出现既有竞争，不宣称硬件断电一致性。
- pytest风格事故注入未执行；本机无Go工具链，未执行Go编译和真实双后端矩阵。
- R21整体继续保持部分交付。

# R13/R21 Outbox完成结果安全排障专项（2026-11-29）

## 依据与范围

- R13要求失败事件可查，R21要求提供可关联的运行排障证据。
- 既有本机只读outbox排障只显示event_id、类型、状态和重试次数，无法直接区分
  partial/failed审计事件。
- 本批只扩展只读安全元数据，不增加HTTP接口、不改投放/重试/回执语义。

## 实现

- 审计事件仅在`event_type`长度1—64、`producer`属于A—G、`outcome`属于冻结枚举时
  输出对应字段。
- `inspect_event_outbox`新增可选`outcome`筛选，只匹配审计事件；CLI通过
  `--outcome success|accepted|denied|failed|partial|canceled`使用同一逻辑。
- 用量事件不复制审计字段；畸形或未知值保持省略，不做宽松透传。
- 仍不输出subject、correlation、evidence、事件正文、认证头、任意扩展字段或路径。
- 输出与现有summary来自同一次队列读取和时钟采样，检查不修改、不投递、不重试。
- 同步修正事件凭据回归中已过时的请求头集合断言，要求每次投递包含正式
  `X-Request-ID`。

## 验证

```powershell
$env:PYTHONUTF8='1'
..\.venv-integration\Scripts\python.exe -W error::ResourceWarning `
  -m pytest -q tests/test_fg_outbox_inspect.py tests/test_fg_event_credentials.py
```

结果：38项通过。新增测试覆盖审计partial元数据、outcome过滤、用量字段隔离、private subject/
correlation/header不泄露；事件凭据测试确认Authorization、Idempotency-Key和
`event_`请求ID均存在。`compileall`、`pip check`和`git diff --check`通过。

完整unittest discovery仍为392项通过、3项显式夹具跳过；pytest函数的outcome过滤
专项已由上述命令执行。

## 边界

- 只证明本机JSONL只读排障，不证明生产日志平台、告警投递或MySQL事件存储。
- 跨页调用间文件可能变化，不提供稳定快照游标。
- R13/R21整体保持开发中或部分交付。

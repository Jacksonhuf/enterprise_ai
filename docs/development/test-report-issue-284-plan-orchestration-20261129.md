# Issue #284 有界多步计划与证据聚合（2026-11-29）

## 范围

Issue #284 指出单次能力调用无法完成订单对比、方案比选、聚合计数和归因。本次在
`ontoexec/app/llm_chat.py` 演示F层增加受控 `PLAN`，只解决本地联调编排，不修改
D/E 单步契约和生产Go Runtime。

## 协议

- 计划必须包含2–3个子步骤；
- 每个步骤只能是 `SERVICE` 或已注册的五类 `TASK`；
- 禁止嵌套 `PLAN`、未知能力、额外身份/授权字段；
- 每步沿用原 `e.invoke` / `d.handle`，仍执行D1校验并写D3证据；
- 硬失败立即停止后续步骤；
- 顶层去重汇总所有 `execution_ids` 和 `evidence_refs`；
- 汇总状态区分 `SUCCESS`、`PARTIAL`、`EMPTY`、`FAILED`；
- 验收台显示“拆成多步查询后对比汇总”，不把多步计划误写为单次直查。

## 验证

### 协议与安全

新增测试覆盖：

- 合法2步计划；
- 拒绝1步、4步、嵌套计划和额外 `principal_context`；
- 两个服务步骤均执行，不丢失前一步；
- 证据/执行号保持2份以上并保持顺序去重。

### 隔离真实D/E

子进程使用临时业务SQLite和平台库，由真实演示F层连续调用两次
`svc.delivery.commit-check`（SO1001、SO1003）：

```text
PLAN status: SUCCESS
plan steps: 2
execution_ids: 8
evidence_refs: 8
elapsed: < 15s
```

这里每个服务步骤继续生成4份D执行证据，没有出现单次结果覆盖前一步凭据。

### 回归

```text
unittest discovery: 417 tests / OK (skipped=3)
plan/security pytest: 16 passed
scenario acceptance:
  metrics/rules 64/64
  four scenarios 37/37
  console 34/34
  demo 25/25
ruff: passed
compileall: passed
```

## 未关闭原因

- 未使用有效商业模型重跑64题；
- “10题至少8题带数字且每结论≥2凭据”的业务验收尚未完成；
- 生产Go F/G 已有自己的多工具Runtime，本切片不等于其联合验收；
- 根因解释质量、15秒端到端SLO、真实A/B/C和联合UAT仍需测量；
- Issue #284 保持开放，R12/R19/R22不得据此关闭。

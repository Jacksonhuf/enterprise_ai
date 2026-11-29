# 主分支承诺/拒答提交安全回归恢复（2026-11-29）

## 背景

`main@b279254`引入承诺口径对齐、LLM拒答和查询归一化后，完整unittest discovery由基线
转为红：

```text
Ran 407 tests
FAILED (failures=17, errors=18, skipped=3)
```

失败并非新功能本身，而是提交同时删除了运行时、安全与数据库边界代码。

## 回归范围

| 模块 | 被破坏的门禁 |
|---|---|
| `scenario.py` | 只读健康检查、事务上下文、临时库原子构建、sample limit |
| `llm_chat.py` | 明确密钥解析、文件/响应上限、严格JSON、意图形状、错误脱敏 |
| `e.py` | 输入/输出Schema校验、UTC时间戳、完整执行ID |
| `adapters.py` | limit/top_k边界、审计并发、严格JSON读取 |

这些问题会影响F/G/D/E主流程和R16/R19/R21，不只是测试兼容性。

## 恢复方案

- 先回到已通过门禁的实现，再选择性保留`b279254`的目标功能；
- 场景库恢复只读健康探针、关闭连接的事务和临时库原子替换；
- 新增`Inbound -> inventory_inbound`受控映射；
- 缺口口径继续采用“成品可用先扣、再按BOM展开”，并输出`gaps_basis`；
- 文档表缺失只映射为`EMPTY/NO_CORPUS`；损坏、权限等错误继续上抛；
- `DOCUMENT_RETRIEVAL`的`top_k`、查询和Graph depth仍执行正整数/上限校验；
- LLM支持受控`REFUSE`，限长且必须包含业务可读的reason/suggest；
- LLM查询归一化只处理已通过形状校验的对象；未知实体、畸形过滤条件仍失败关闭；
- 密钥、严格JSON、响应大小、输入输出Schema、UTC时间及审计锁保持原门禁。

## 验证

```text
unittest discovery: Ran 414 tests / OK (skipped=3)
affected pytest: 17 passed
new regression unittest: 7 passed
scenario acceptance:
  metrics/rules 64/64
  four scenarios 37/37
  console 33/33
  demo 13/13
ruff: target files passed
compileall: passed
dependency check: 30 packages compatible
git diff --check: passed
```

## 边界

- 验证使用仓库合成数据和本地Mock/受控适配器；
- 场景验收使用隔离临时库；
- 未验证真实商业模型、真实A/B/C、G1、MySQL/PITR、多实例SLO或联合UAT；
- R12、R16、R18、R19、R20、R21、R22仍保持开发中或部分交付。

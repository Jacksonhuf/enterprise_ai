# R19 D3证据摘要完整性测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复D3证据`result_digest`和上游TTL/B2/B3文件摘要以`sha256:`为前缀但截断
的问题。不改变证据保存、脱敏、所有者授权或证据响应Schema。

依据：

- 标为SHA-256的摘要应使用完整256位输出。
- 摘要必须对规范化JSON稳定复算，键顺序不能影响结果。
- 历史数据不做破坏性批量改写。

## 2. 实现

- `d3._digest`使用`json.dumps(ensure_ascii=False, sort_keys=True)`规范化。
- 对UTF-8编码结果计算完整SHA-256。
- 输出固定为`sha256:`加64位小写十六进制。
- 上游TTL/B2/B3文件指纹同样使用完整SHA-256。
- 规范化JSON摘要拒绝NaN和正负Infinity，避免非标准JSON输入。
- 新证据使用完整摘要；历史短摘要保持可读，不自动冒充新算法结果。

## 3. 验证

新增D3/上游文件/非有限值摘要专项，使用中文、不同键顺序及UTF-8文件内容，与标准库
SHA-256逐字节对比，验证格式固定为64位hex且非有限值无法生成摘要。

证据完整性/上游安全/证据契约/订单核心关联8项通过：

```powershell
$env:PYTHONUTF8='1'
$python=(Resolve-Path '..\.venv-integration\Scripts\python.exe').Path
& $python -W 'error::ResourceWarning' -m unittest -v tests.test_fg_evidence_integrity tests.test_fg_evidence_contract tests.test_fg_integrated_orders_core
```

完整非pytest回归：

```text
84个测试文件
332/332通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮分别耗时31.738秒、33.735秒、31.777秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个共享壳豁免。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）与
`git diff --check`亦通过。

## 4. 边界与后续

- 历史证据中的截断摘要不批量重算，需独立迁移方案。
- 本批不证明真实D3证据库、上游文件发布流程、MySQL、多实例或远端审计已按完整摘要校验；
  也未评估历史非标准结果是否会阻断旧数据重放。
- 当前环境无pytest，pytest风格事故注入未执行；未安装依赖。
- 本机未执行SLO或联合UAT。

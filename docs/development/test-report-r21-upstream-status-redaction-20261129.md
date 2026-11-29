# R21 上游状态路径脱敏测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮修复原生上游状态接口的数据库和材料目录路径泄露，修改限
`ontoexec/app/upstream.py`、`ontoexec/app/api.py`、专项测试及开发文档。

依据：

- R21日志和可观测输出不得泄露本机敏感路径。
- 既有上游表详情已只返回目录名/安全摘要的边界。
- 原生状态接口无需向调用方暴露实际安装目录。

## 2. 修复问题

`upstream.status()`返回绝对`db`路径和材料目录名；`/upstream/v1/status`又在
顶层db和mapping.db返回绝对路径。即使表详情已脱敏，状态接口仍可泄露部署布局。

## 3. 实现

- upstream状态固定`root="configured"`。
- db只返回`upstream.db`文件名。
- API选择实际数据源后只返回`upstream.db`或`scenario.db`文件名。
- API层覆盖顶层与mapping的root/db，不依赖upstream实现永久正确。
- available=false原因保持固定，不包含搜索路径。

## 4. 验证

专项：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_fg_upstream_status_redaction tests.test_native_json_integrity tests.test_fg_upstream_table_safety
```

结果：9项通过。状态文档和HTTP响应均不包含私有临时目录、绝对盘符或目录名；
db仅出现文件basename，root固定configured。

当前完整非pytest回归：

59个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`195/195` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批不改变上游文件哈希、资产计数或表数据，不隐藏非路径诊断信息。
- 运行者若直接读取本机数据目录仍可获取路径；本批只约束HTTP/API状态输出。
- 真实代理/网关、访问日志与生产监控配置未在本机验收。
- pytest风格矩阵未执行；本机无Go工具链。
- R21整体继续保持部分交付。

# R21 原生 D/E 有限 JSON 入口测试报告

日期：2026-11-29（北京时间）

## 1. 范围与依据

本轮将NaN/Infinity拒绝补到旧原生D/E HTTP写入口，修改限
`ontoexec/app/api.py`、有限值辅助函数命名、专项测试及开发文档。

依据：

- 标准JSON不允许NaN/Infinity。
- Python `json.loads`默认接受这些扩展。
- R21默认拒绝和R11契约外输入边界。

## 2. 修复问题

F/G统一校验器已有有限值检查，但原生`/d/v1/tasks`、`/d/v1/validate`、
`/e/v1/services...`、E invoke及授权Mock仍可把非有限float直接交给
handle/define/store。

## 3. 实现

- 将有限值检查公开为`validate_finite_json_numbers`。
- 原生HTTP写入口在业务处理前调用：
  - D任务与validate。
  - E定义、发布、退役与调用。
  - 授权Mock及演示/Mock写入口。
- HTTP层将DeError转换为400，detail.error.code=INVALID_REQUEST，
  detail.path只包含字段路径。
- 合法整数、有限浮点、布尔与null保持原值。

## 4. 验证

专项及相邻边界：

```powershell
$env:PYTHONUTF8='1'
python -W error::ResourceWarning -m unittest -v tests.test_native_json_integrity tests.test_fg_json_request_integrity tests.test_fg_admin_endpoint_guard tests.test_fg_limit_bounds
```

结果：15项通过。新增2个原生HTTP测试：NaN直接D任务不调用handle；Infinity服务
定义不调用E define/store。错误路径不回显数值。

当前完整非pytest回归：

57个测试文件在将 `ResourceWarning` 提升为错误后连续3轮均为
`189/189` 通过，三轮退出码均为0。四项R02/R18契约门禁、Python `compileall`、
`pip check` 与 `git diff --check` 全部通过。

## 5. 边界与后续

- 本批覆盖HTTP JSON解析后的有限值检查，不拒绝超大但有限的数值，也不替代正式
  业务范围校验。
- 进程内直接调用各模块函数不经HTTP时仍需按函数入口复核。
- 真实代理/网关、Go客户端与生产网络未在本机验收。
- pytest风格矩阵未执行；本机无Go工具链。
- R21/R11整体继续保持部分交付。

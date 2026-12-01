# R15 固定上游 Bootstrap 幂等修复（2026-12-01）

## 问题

在已存在 `.source-revision` 且固定上游源码完整时，`scripts/import-source.py`
调用 `git apply --check` 仍因上游文件的空白/换行差异拒绝
`cbdcebab-r15-route-count.patch`。该补丁的实际语义尚未应用，但正常 bootstrap
无法继续水合，导致 Go API 测试包在模块加载阶段失败。

## 修复

- 固定补丁检查、应用与反向检测统一使用 `--ignore-whitespace`；
- 每个允许后续演进的补丁必须声明显式文件与语义后置条件；
- 正向和反向都无法应用时，只有全部后置条件命中才视为已应用；
- 未知补丁或任一后置条件缺失继续失败关闭；
- 新增已应用、后置条件缺失和未知补丁三类离线回归。

该修复不忽略任意失败，也不改变固定上游版本或产品接口。

## 验证

```text
scripts/import-source.py                  PASS
Applied upstream patch                   PASS
test_bootstrap_source_inventory.py       3/3 PASS
```

补丁首次在当前工作区成功正向应用，随后再次执行 bootstrap 可按反向检查或后置条件
幂等识别。真实 MySQL R05–R08/R20 测试见 MySQL 专项报告；本报告不把 bootstrap
通过等同于生产构建、正式宿主替换或联合 UAT。

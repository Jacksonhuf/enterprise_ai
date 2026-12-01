# R19 隔离供应链验收复盘（2026-12-01）

## 范围

在临时 D/E 数据目录和 `DE_FG_DOWNSTREAM=rules` 下重跑当前 HEAD 的可重复夹具，
不改仓库数据、不连接真实 C2/G1：

```text
python -m pytest -q ontoexec/tests/test_fg_validation_fixtures.py
python ontoexec/scripts/check_scenario_acceptance.py
```

## 结果

```text
validation fixture tests          20/20 PASS
calculations / registry          64/64 PASS
four scenario services           49/49 PASS
console                          34/34 PASS
conversation demo                96/96 PASS
isolated scenario acceptance     PASS
```

覆盖包括：

- SO1002 四物料合成缺口表；
- 无缺口、低数量、非法订单和输入缺失/边界；
- 无权限、退役版本、NULL/缺行；
- 超时、PARTIAL 门面和错误信封；
- 服务/直接执行 HTTP 403/429/502/504；
- G1 obligation fail-closed、ROW_FILTER 授权交集；
- 四个场景服务的规则结果和证据回查；
- 错误输入、默认值、证据反查和控制台/对话演示。

测试环境出现 `starlette.testclient` 弃用提示，不影响本轮失败/通过判定；未修改依赖
版本以避免把非功能告警扩大为供应链升级。

## 边界

本轮全部是可重复合成夹具，不是真实供应链数据。真实 C2/G1 提供方、数据库、权限、
ROW_LIMIT/TIME_WINDOW 等未冻结 obligation 和双进程故障矩阵仍未验收，R19 保持
开发中。

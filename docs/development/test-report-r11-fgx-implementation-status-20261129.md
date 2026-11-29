# R11 FGX实现状态元数据一致性专项（2026-11-29）

## 结论

本轮修正v0.3配套OpenAPI中已滞后的实现状态元数据，并增加可重复门禁。协议路径、
请求/响应Schema、错误码、授权逻辑和业务结果均未改变。

12个已有Python提供方路由标为`LOCAL_IMPLEMENTED_NOT_PRODUCTION_ACCEPTED`：

- FGX-03/04/05/06/07/08/09/11/14/15/16/17。
- 每个操作通过`x-local-evidence`绑定至少一份本地非pytest契约测试。
- 该状态只证明固定源码中存在路由和所列本地证据，不证明部署、真实上游、
  MySQL事务、多实例或联合UAT。

FGX-01/02/10/12/13保持`NOT_IMPLEMENTED_IN_AUDITED_FORKS`，因为没有证据证明
审阅源码中的Go提供方路由。FGX-18保持`PROPOSED_NOT_IMPLEMENTED`。现有Python
客户端适配器、本机TCP测试夹具和回调发送能力不能提升这些提供方状态。

## 修改

- `contracts/api/fg-ae-v0.3.json`：增加实现状态图例、12个本地状态及证据引用；
  未改动协议Schema。
- `scripts/validate-fg-ae-implementation-status.py`：校验18个操作ID唯一、12个
  本地方法与规范路径存在于`fg_api.py`、证据位于测试目录且文件存在、6个非本地
  操作状态不被误升级。
- `ontoexec/tests/test_fg_ae_implementation_status.py`：3项正向/负向元数据测试。
- `Makefile`：新增`validate-fg-ae-status`，并纳入`check-de`。

## 验证结果

元数据门禁：

```text
OK: FGX implementation metadata (12 local routes, 6 non-local operations)
```

12个操作对应契约回归：

```text
Ran 73 tests in 3.026s
OK
```

完整非pytest基线：

```text
86个测试模块
335/335通过
连续3轮，三轮退出码均为0
ResourceWarning提升为错误
```

三轮墙钟分别为32.731秒、32.732秒、33.729秒；`unittest`报告测试耗时分别为
30.318秒、30.647秒、31.673秒。

四项R02/R18契约门禁全部通过：

- R18 manifest：41个抽页。
- R02/R18 shared-shell：3个已解决共享壳 slug。
- R02 matrix：17个设计条目、41个R18 slug。
- R02 D/E matrix：3个条目，provider=`de-fg-api`。

Python `compileall`、`pip check`（`No broken requirements found.`）、
`git diff --check`和改动/未跟踪文件秘密模式扫描（231个文件，0命中）通过。

## 未关闭

- 正式`ExecutionRequest`的preconditions/rule_ref兼容差异。
- PARTIAL/EMPTY业务结果是否套用`output_schema`。
- `CancelRequest`的Go `session_id/message_id`兼容扩展。
- 真实SSO/JWT、撤销/轮换、G1、C2、Go capture和双后端编译。
- 真实MySQL事务、多实例、PITR、SLO及联合UAT。

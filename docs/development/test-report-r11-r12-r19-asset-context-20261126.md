# R11/R12/R19：资产上下文契约与执行就绪测试报告

日期：2026-11-26（北京时间）。基线：main@96ae40ea787c65d20431f27ebd475d5236819ae9，PR200。

## 任务与设计依据

目标：消除真实D/E将未接通指标误报READY，以及资产上下文请求/响应偏离冻结契约的问题。
依据：剩余执行计划批次2、contracts/api/fg-ae-v0.3.json中AssetContextRequest/Response、
A上下文/B专业定义/C2数据访问/D受控执行/G当前授权边界。正式设计入口位于
modules/ontologymodel/docs/00_current_project_baseline_index.md；不修改A/B/C内部实现。

输入为既有资产上下文请求与BASIC_METRIC目标请求；输出为契约内上下文或既有错误。
回执仍由D/E桥接运行内存管理，业务资产及事实数据不由本批写入。无DDL、前端、依赖
清单、指标算法或模块写入权威变更。新导入Python主体文档与既有用户确认Go F/G工程
的跨团队基线差异沿用上批登记，不擅自迁移。

## 实现

- chip-gap-metric尚无F/G parameters/result到native D metric_ref的正式执行桥接，
  rules/integrated两种模式及全部上下文级别统一返回NOT_READY并说明限制。
- 即使绕过上下文直接调用该指标，也在任务读取、执行日志认领、D派发前503拒绝，
  code=CAPABILITY_UNAVAILABLE、retryable=false；其他native指标没有改动。
- 按冻结请求Schema校验asset_refs对象、数量、ID字符串、必填level和未知字段；错误400。
  AssetRef不包含version，非法版本字段不得被静默忽略。服务端仍返回resolved_version。
- 响应移除Schema未定义的item.level。权限逐资产检查，失败不签发整批上下文回执；
  授权通过后未知资产404，权限拒绝/回调故障403。上下文回执不代表执行就绪。
- 本地内联请求校验规则避免D/E容器依赖仓库外contracts目录；测试使用冻结Schema
  校验实际请求/响应，防止实现自证。新增测试纳入make check-de。

## 测试证据

Python专项：

```sh
python -m pytest -o addopts= -q ontoexec/tests/test_fg_asset_context_contract.py
```

26项通过。覆盖两种模式/三个级别、知识非执行资产、未知资产整批失败、15种非法请求、
直接绕过上下文、权限拒绝和回调不可达。直接请求断言任务读取及D处理器均未调用。
授权回调在这些专项中为协议测试替身，不能视为生产SSO/C2已接通。

真实Go/D/E专项（backend/platform）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 ./internal/platform/api \
  -run '^TestFGDEAssetContextReadinessContractAndRevocation$'
```

通过，2.665秒。实际独立D/E进程、签名委托、Go权限回调；验证三种级别、非法version
请求、直接调用拒绝与撤销grant-metric-context后403。业务用量保持零。
使用现有demo身份与rules模式，不外推真实企业SSO或生产数据能力。

完整D/E门禁（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

66+123+9=198项测试、9个subtests通过；R02三项接口矩阵校验通过。
pytest框架有弃用警告。源码compileall及git diff --check通过。
完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

通过：API 108.540秒、runtime 4.065秒，其余平台及命令包检查通过，包含此前恢复/真实
D/E/SIGKILL回归。无专用MySQL DSN，真实MySQL测试未执行。远端CI按最终head另行核实
并记录PR说明，不用本地结果推断远端CI通过。

## 开发进度

本批完成真实D/E资产上下文的就绪状态校正与冻结契约对齐。R11/R12/R19仍部分交付：
正式A/B/C指标桥接、可信执行上下文回执消费和跨重启、资产退役生命周期、真实数据
不可达/超时及版本冲突矩阵仍待。Mock指标成功不是这些任务的验收证据。
R14、真实MySQL/生产多实例等上批未完成项保持开放，不按测试/PR数量推算产品完成率。

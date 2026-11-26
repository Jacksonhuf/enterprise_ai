# R13/R21 事件服务凭据轮换与队列认证头清理测试报告

日期：2026-11-26（北京时间）。基线：main@038afb8e67a214f62e21999fe1f0c3daa3aeb7e5，PR208。

## 目标、契约与范围

修复事件重试依赖历史认证头的问题，并停止新队列保存请求凭据。依据FGX-10/12在
contracts/api/fg-ae-v0.3.json的ServiceAuth定义、Go InternalHandler服务认证实现及
R13/R21投递运维。D/E处理事件传输元数据，G保持接收/去重权威；其他业务委托身份
检查仍按原契约。只修改D/E事件模块、测试、Makefile和开发/运维文档，无前端、G接口、
A/B/C、DDL或依赖变更，沿用既有正式设计与跨团队工程边界。

## 实现

- 每次事件发送从当前进程COGNARA_SERVICE_TOKEN构造认证，仅允许audit/usage两类
  事件目标，不转发提供的Authorization、委托令牌或任意额外请求头。
- 新记录保留headers={}格式键，不保存请求认证。正常入队原子写入时，同时移除旧
  队列headers；有效配置的投递准备也在任何HTTP请求前原子清理旧headers。
- 清理不修改业务事件ID/主体、重试次数或退避时间。迁移失败保留旧文件、不发请求。
  缺当前令牌/URL时不回退旧凭据，不增加尝试次数；旧文件留待后续有效写入/投递迁移。
- 健康和排障仍只读，不执行迁移。生产配置更新通常需要协调G/D/E并重启，本批不提供
  令牌热更新接口，不等于企业SSO/JWT轮换或历史备份已清理。

## 测试证据

新增13项专项：新记录无认证头、完成事件组只发当前服务认证、两类事件逐次读取当前
令牌、旧队列回调前清理且失败保留、入队同事务清理、两种迁移落盘故障、两种缺配置、
直接缺令牌拒绝、未知目标不发送令牌，以及只读查询不迁移。记录体、ID和原重试状态
得到单独核对，不用清理传输头去改写业务主体。

```sh
NO_PROXY=127.0.0.1,localhost python -m pytest -o addopts= -q \
  ontoexec/tests/test_fg_event_credentials.py \
  ontoexec/tests/test_fg_event_receipts.py \
  ontoexec/tests/test_fg_outbox_concurrency.py
```

55项通过（13项新增、27项严格回执、15项队列并发/原子恢复）。

新增Go真实联调TestDEEventRetryUsesCurrentCredentialAfterRestart，分别使用JSON和
SQLite接收存储：旧令牌向实际G接收端投递被401拒绝，队列记录原ID留存、认证头已
清理；重开G存储并启动使用当前令牌的新Python发送进程，原事件被接收一次。重试
期限推进只在测试目录，不增加生产重置入口。专项通过，2.576秒。
该测试覆盖服务令牌配置恢复/轮换边界，不冒充企业身份发行方或生产密钥平台验收。

完整D/E门禁（仓库根目录）：

```sh
NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' \
make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1
```

186+123+9=318项测试及9个subtests通过；R02三项矩阵通过，有既有框架弃用警告。
源码compileall及git diff --check通过。

完整Go竞态命令（backend/platform，Go 1.26.0）：

```sh
COGNARA_REQUIRE_FG_DE_TESTS=1 NO_PROXY=127.0.0.1,localhost \
go test -tags=nomsgpack -p 2 -race -count=1 -timeout=180s \
  ./internal/platform/... ./cmd/cognara-dev ./cmd/cognara-migrate-applications
```

完整Go竞态回归通过（API 122.009秒、runtime 3.828秒，其余平台及命令包通过），包含
新增真实令牌恢复/存储重开投递、空闲worker和既有回执/SIGKILL恢复。最终head远端CI
另行核实并记录PR，不以本地结果替代远端CI或生产验收。

## 开发进度与限制

R13/R21本批事件凭据切片完成，整体仍部分交付。首次入队事务缝隙、真实MySQL同事务、
生产密钥管理/轮换、SSO双身份、告警及多实例继续等待验收。没有专用MySQL DSN，
不登记真实MySQL通过。迁移只覆盖当前队列逻辑文件，不保证历史备份清理；配置缺失
或迁移落盘失败时不宣称已完成清理。耗尽记录不因轮换重置，R09及既有R14等开放任务
不因此关闭，不按测试或PR数量推算产品完成百分比。

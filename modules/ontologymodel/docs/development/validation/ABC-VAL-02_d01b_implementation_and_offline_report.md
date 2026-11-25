# ABC-VAL-02｜D01-B 一键发布并启用实现与离线报告

**2026-11-23｜D01-B 离线通过｜真实组件未运行**

## 实现结果

可信用户一次明确的「发布并启用」意图可调用进程内 `PublishAndEnableService.execute(evidence, consent)`。服务依次正式发布 A5 修订、准备及验证 C2 候选、签发确切的单次激活确认、显式激活，并通过公开接口读回 A5 正式记录、C2 当前指针和候选证据。状态可通过 `get_status(evidence, operation_id)` 单独查询。未挂载 HTTP 或前端入口。 [实现](../../../backend/src/cognitive_platform/a5_publish_enable.py) · [D01 决策依据](ABC-VAL-01_scenario_baseline_and_execution_plan.md)

| 顺序 | 实际行为与事务边界 |
|---|---|
| 1. 验证意图并认领 | 从可信 `IntentAuthority` 解析不透明凭证，复核原用户及适用的受托应用、操作 ID、A5 确切修订和内容摘要、预期正式代次、C2 原指针及最后配置序号、有效期。A5 自有的操作记录以操作 ID 唯一认领。同一操作重复提交时核对原意图并只做读回 |
| 2. 正式发布 | 使用 D01-A 的 `A5Service.publish`，按预期代次比较写入正式指针。传入操作 ID 时，在同一 A5 事务中核对操作记录的主体、Mapping、修订、摘要和代次，并标记已发布。草稿与确切修订读取沿用 D01-A |
| 3. 准备及验证 | C2 在本地槽位锁内比较意图绑定的原指针和最后配置序号，并复核 A5 正式修订、摘要及证明，然后准备候选。若这次准备清除异依赖旧指针，关联同一个操作 ID。准备结果持久记录操作 ID 和后续激活的确切预期指针。运维 Port 负责加载确切工件，C2 通过实际验证入口检查部署绑定。通过只产生 `VALIDATED` |
| 4. 可信确认及激活 | 编排根据已经验证的确切 `ConfigRef`、原意图和准备回执签发一次性进程内凭证。C2 核对操作、候选、预期指针、配置序号及有效期，继续执行原有授权、依赖与部署检查，取得匹配 G2 回执后显式激活。普通客户端提交的字符串、对象值或布尔字段不能成为该凭证 |
| 5. 状态与证据对账 | A5 发布和 C2 各控制面事务独立。用实际持久指针、确切候选和激活事件引用判断启用，再以当前依赖复核有效性。`ACTIVATION_AUTHORIZED` 回执本身只代表获准提交。状态分为 `NOT_PUBLISHED`、`PUBLISHED_NOT_ENABLED`、`ENABLED`、`STATE_UNKNOWN`。执行错误和读回错误分字段返回 |

允许正式发布后尚未启用的窗口。正式依赖变化后旧配置不能继续消费。操作失败、完成或处于未结束记录时，同一操作 ID 的重试均只对账，不自动重新发布、准备、验证或激活。进程中断后没有自动接管。本轮也未增加「仅启用已发布版本」入口。 [A5 契约](../../../contracts/BE-05_a5_mapping_contract.md) · [C2 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md)

## 文件变更

| 文件 | 变更 |
|---|---|
| [a5_publish_enable.py](../../../backend/src/cognitive_platform/a5_publish_enable.py) | 新增固定顺序编排、可信意图和运维 Port、单次确认、受权状态读回 |
| [a5_model.py](../../../backend/src/cognitive_platform/domains/a_assets/a5_model.py)、[a5_service.py](../../../backend/src/cognitive_platform/domains/a_assets/a5_service.py)、[a5_mysql.py](../../../backend/src/cognitive_platform/domains/a_assets/a5_mysql.py) | 新增操作记录及主体／内容摘要，扩展可选操作关联，使正式发布同事务标记。新增 A5 自有的 MySQL 操作记录适配 |
| [c2_model.py](../../../backend/src/cognitive_platform/domains/c_resources/c2_model.py)、[c2_service.py](../../../backend/src/cognitive_platform/domains/c_resources/c2_service.py) | 新增指针及序号比较、准备关联回执、受权读回、按操作签发的确认校验。原有 C2 配置表以 JSON 保存新增状态，无 C2 DDL 变更 |
| [003_add_a5_publish_operation.sql](../../../scripts/migrations/a5/003_add_a5_publish_operation.sql) | 新增 A5 操作记录表，唯一操作 ID，并引用 A5 自己的确切候选。迁移 `001`、`002` 原件保持 |
| [D01-B 专项契约测试](../../../backend/tests/contract/test_d01b_publish_enable.py)、[C2 测试夹具](../../../backend/tests/unit/test_be10_c2_runtime.py) | 新增正例、故障和对账测试。既有 C2 夹具仅暴露可注入的测试身份及确认 |
| [A5 契约](../../../contracts/BE-05_a5_mapping_contract.md)、[C2 契约](../../../contracts/BE-10_c2_runtime_provider_contract.md) | 同步入口、权限、状态、无重复执行的重试语义及局部事务边界 |

未修改 D/G、C1、BE-08 或正式 F／前端。既有 BE-09/10 和 D01-A 工作区文件保留，C2 补丁限上述公开能力。Git HEAD 保持 `6cb8a7e90a7aef839b94361312322dcb0b4298ec`，暂存区为空。

## 离线验证结果

最终执行使用项目已有虚拟环境。以下命令从仓库根目录运行，禁用 dotenv、外部 pytest 插件加载及 pytest 缓存。临时目录使用工作区内唯一目录。两组均退出 `0`。

```powershell
$env:PYTHONPATH=(Resolve-Path ./backend/src).Path
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:PYTEST_PLUGINS=''
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp 'C:\enterprise-cognitive-platform\.tmp\d01b-0-1e88050823e547d79a89b8bfedef7b61' backend/tests/contract/test_d01b_publish_enable.py
& ./.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp 'C:\enterprise-cognitive-platform\.tmp\d01b-1-06f74301b4164fcbb1681d2394373639' backend/tests/unit/test_a5_mapping.py backend/tests/contract/test_a5_contract.py backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_be10_c2_contract.py backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py
```

| 执行 | 结果 |
|---|---|
| D01-B 专项 | **20 通过**，3.97 秒 |
| A5、C2、BE-08 受影响单元与契约回归 | **144 通过**，3.18 秒 |

| 场景 | 实际断言 |
|---|---|
| 保存草稿和一键正例 | r2 草稿保存后 r1 仍可查询。一键完成 r2 正式发布及确切候选激活，G2 事件和运行证据关联同一操作 ID |
| 保存、静态校验或候选验证 | 单独调用皆未切换 r1。无可信确认的手工激活被拒绝 |
| 验证失败 | r2 正式保留，候选 `FAILED`，返回 `PUBLISHED_NOT_ENABLED`，不重建候选 |
| 伪造、过期、错绑及重放 | 拒绝伪造意图和确认、错误主体、Mapping 摘要错配、配置或指针错绑、单次确认重放。确认在审计期间过期也不能提交激活 |
| 并发及漂移 | 外部查询先清空旧指针时本次准备拒绝。并发追加另一候选后，即使指针仍为空，激活也拒绝。撤销正式修订后阻止旧配置查询，状态读回反映失效 |
| 重试与 A5 提交确认丢失 | 同一操作运行期间、完成后及失败后再次提交均只读回。不能用同一 ID 更换原请求。A5 已发布后确认丢失仍可读回已发布且未启用 |
| G2 故障、C2 提交结果不明 | G2 回执失败保留已验证但未启用状态。有 G2 授权回执时分别模拟 C2 回滚、提交后确认丢失，读回分别为未启用和已启用。读回故障显示 `STATE_UNKNOWN` |
| SQL 契约 | 用 Connector 替身核对参数绑定及操作标记不匹配时回滚事务。真实 MySQL 持久化及并发锁待专项 |

## 真实代码、测试适配及尚未验证

| 范围 | 本轮执行内容 |
|---|---|
| 真实平台代码 | A5/D01-A 发布及授权、D01-B 编排及一次性确认、C2 上游观察和控制面、OBDA 编译、Ontop Adapter 的绑定与查询处理、B1/C1/A6 的公开服务和 BE-02 授权检查。MySQL A5 适配执行的是源码 SQL 调用路径，Connector 为替身 |
| 测试适配 | 用户与受托应用、显式意图、专业审核、C1 可用性、G2 回执和部署清单均由专项夹具提供。域持久与 C2 槽位采用内存替身，提交前回滚／提交后丢失确认由故障注入。Ontop 使用 `httpx.MockTransport` |
| 真实环境待验证 | MySQL 的迁移、跨连接持久化、锁与权限、真实提交异常恢复。Ontop 实际工件加载、范围下推、实例生命周期。正式 G1 可信点击及身份接入、G2 回执持久读回也待联调。一次性确认仅在同一受信进程内交接，跨进程确认和中断接管未实现 |

本轮未连接任何真实数据库或组件，未执行 `002` 或 `003`，未使用真实凭据。D01-B 离线通过不改变 `POC-ONTOP-01` 或 `ABC_BACKEND_E2E` 的状态。

## 下一轮 A5 真实 MySQL 最小专项

1. **隔离及许可。** 另行批准具体 MySQL 实例及 UUID、新隔离 schema、允许的 DDL/DML、迁移／应用／独立只读账号、凭据短期注入、并发测试及终态处理。旧 BE-08/10 授权和账号不能复用。只验证 A5 时使用本地合成候选及可信 B1/C1 测试输入，无需起 Ontop 或接真实 G1/G2。
2. **显式迁移。** 从空隔离库应用 A5 `001`。先保存一条合成草稿，再应用 `002`，核对历史草稿未回填为正式。验证 D01-B 的操作记录时应用追加的 `003`。当前 D01-A 公开调用可单独在 `002` 下验证。DDL 不随应用启动运行。
3. **事务和并发。** 用独立连接核对首次正式发布竞争及同一正式代次更新竞争，期望只一方提交。覆盖撤销、重发、新草稿不改变正式选择、跨连接正式记录读回、显式拒绝及数据库读取故障。D01-B 增测同操作 ID 唯一认领、正式指针及已发布标记同事务提交、操作标记失配引发回滚、再次连接读回已完成和已发布位。提交确认丢失的验证需列明可控故障注入方式。
4. **最小权限与取证。** 迁移账号限隔离对象的 CREATE／REFERENCES。A5 应用账号限已有候选所需权限，以及正式表 SELECT/INSERT 和限定列 UPDATE。验证 `003` 时追加操作表 SELECT/INSERT 和限 `published/finished/failure_code` 的 UPDATE。独立核验账号仅对授权表 SELECT。保留版本、摘要、事务结果、行计数及非敏感状态，不保留凭据或原始连接异常。
5. **停止条件。** 实例、目标、版本、摘要或权限与批准不符即停止。提交结果不明先只读对账。终态按批准范围锁定本次账号并记录残留对象，清库、删账号和重新解锁分别批准。本次专项启用和执行仍等待指令。

迁移原件 SHA-256

| 文件 | 摘要 |
|---|---|
| [001](../../../scripts/migrations/a5/001_create_a5_mapping.sql) | `206bf2fb9902a9864ee6e250de5d3b883b4349955725c724819ecd6ff42615c2` |
| [002](../../../scripts/migrations/a5/002_add_a5_release.sql) | `9188756a89b7875286ab821b2209d9bb25ac55167a5043d5184ca2bcee6e48e7` |
| [003](../../../scripts/migrations/a5/003_add_a5_publish_operation.sql) | `615285382014c312247c58e6ff23f56ecba6e8ab7fa970743967e382be9fae36` |

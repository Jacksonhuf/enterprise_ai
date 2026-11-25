# BE-02 A/B/C模块边界与安全契约工程执行报告

## 1. 执行摘要与真实性

2026-11-19（北京时间），仓库 `C:\enterprise-cognitive-platform`，分支 `master`，HEAD `3d27ff31fd0a236871c61c8bdc65f1e69a3e46cb`。

工程执行状态 **COMPLETED**，人工审查 **PENDING_APPROVAL**。本次新增最小内部安全上下文、错误、G1 默认拒绝接口、三份测试和两份逻辑契约。新增测试收集/完成/通过69项，失败0、跳过0，退出0；经负责人批准的正常本地 PowerShell 健康回归收集/完成/通过1项，失败0、跳过0，退出0。首次受限环境健康测试30秒超时，原始状态保留 BLOCKED，具体根因 NOT_VERIFIED；未改代码或断言绕过。

本任务属于 shared 技术基础及 G1 内部调用边界，A/B/C 仅文档契约。输入是经提供方核验的不透明证据、操作/资源/范围，输出为明确拒绝或原请求约束。无业务数据写入，无生产认证适配、策略持久化或数据库过滤。所有允许测试使用明确测试替身；真实企业身份、后台 Agent、数据库/专业组件权限 PoC 均 NOT_RUN。不能据此宣布 G1 生产安全完成或正式验收。

## 2. 正式依据及真实工程差异

已核对 AGENTS、当前基线索引及完整 BE-02 V1.0，读取/核查以下任务相关依据：

| 依据 | 本次使用内容 |
|---|---|
| 业务蓝图、能力目录、决策日志 V1.2 | A/B 分工、A5/C2、C1、CAP-032；DEC-004/006/010—018/033—037及 SUPERSEDED |
| 产品设计 V1.1 | 角色与责任不等于授权、双身份、资源和数据范围、A/B/C、运行约束 |
| 总体技术架构 V0.3 | §3依赖、§4数据权威、§7逻辑接口、§8工程约束 |
| 技术决策与工程参考 V0.3 | G-SEC、ENG、ENG-SEC、ENG-INT、内部错误原则及 OPEN |
| 修订登记 V0.3 §0/8 | 当前23 APPLIED、3 PARTIALLY_APPLIED、0完全 PENDING；仅文档回写 |
| 技术架构交接 V0.3 | OPEN、组件验证未通过及后续工程责任 |
| BE-00报告 20261119 | 历史检查/阻塞证据，不当作当前快照 |
| `docs/development/BE-01_backend_engineering_foundation.md` | 实际文件标题 V1.0.1；与本次任务书列举的候选历史路径不同，无内容版本冲突 |
| BE-01工程报告及工程约定 | 现有显式 router、装配/分层、安全纪律与受控测试方式 |
| README、requirements、现有源码与测试、已安装 dotenv 源码 | 实际解释器/运行方式/导入副作用；未执行安装指令 |

BE-01实际任务书就是上表路径；未发现需迁移至 `01_backend_engineering_foundation.md` 的理由，未重命名/复制/覆盖。真实 main.py 已 include_router，api/health.py 返回固定健康响应，config.py 导入调用 load_dotenv，db.py 仅基础连接；A/B/C/G 和 shared 在开始时无代码。BE-00 所称修订登记/BE-01任务书缺失已不符合现在事实。AGENTS §17 的内联 health 描述早于 BE-01 拆分，以真实代码为准，不修改基线。

身份协议、可信生产来源、后台 Agent 放行、REST路径/Schema、HTTP错误映射、权限下推和版本兼容算法可在本次范围内避开，均未裁决。FastAPI正式候选状态与本地采用事实分别保留。D技术专题重复DEC-019—021编号保持OPEN，不恢复DEC-016/035旧逐业务执行定义。

## 3. Git起止与用户工作保护

起止根目录、分支和完整HEAD一致；暂存区起止均为空。原有未暂存修改 `.env.example`、`AGENTS.md`、`README.md`、`requirements.txt` 保持不变；tracked diff起止均4文件，+379/-164。

初始17份未跟踪文件全部保留：

```text
backend/src/cognitive_platform/__init__.py
backend/src/cognitive_platform/api/__init__.py
backend/src/cognitive_platform/api/health.py
backend/src/cognitive_platform/config.py
backend/src/cognitive_platform/db.py
backend/src/cognitive_platform/logging_config.py
backend/src/cognitive_platform/main.py
backend/tests/integration/test_mysql_connection.py
backend/tests/unit/test_health.py
docs/03-architecture/03_baseline_revision_guide_v0.3.md
docs/development/BE-00_backend_baseline_inspection.md
docs/development/BE-01_backend_engineering_conventions.md
docs/development/BE-01_backend_engineering_foundation.md
docs/development/BE-02_module_boundaries_and_security_contracts.md
docs/development/reports/BE-00_backend_baseline_report_20261119.md
docs/development/reports/BE-01_backend_engineering_report_20261119.md
docs/development/reports/BE-01_diagnostic_report_20261119.md
```

只读Git命令使用 `--no-optional-locks`：rev-parse --show-toplevel、branch --show-current、rev-parse HEAD、status --short --branch --untracked-files=all、diff --stat、diff --cached --stat、diff --check。未执行任何Git写操作。

新建前确认9个目标不存在；阶段0保存47个非秘密项目文件的路径/长度/SHA-256内存快照，排除 `.git/.venv/.tmp/node_modules` 和真实 `.env`。报告前复核55份文件：47份既有文件哈希全部一致，只多出下表前8份。最终实际复核含本报告56份，47份既有文件及报告外8份交付物均与各自快照一致，仅新增本报告；分支/HEAD/暂存及tracked差异再次核对不变。此快照覆盖项目实物及已有缓存；没有新增字节码或pytest缓存。不对未检查的Git/依赖内部文件作完整性保证；真实 `.env` 内容未读取、未哈希。

## 4. 逐文件交付与实现审查

全部为第8章授权的新文件，无既有文件修改：

| 路径 | 实际用途/消费者 |
|---|---|
| `contracts/BE-02_abc_module_contracts.md` | A/B/C写权、输入输出、公开方向、失败/安全/版本及BE-03/04/05交接 |
| `contracts/BE-02_g1_security_contract.md` | 实际G1内部接口、信任边界、拒绝、范围约束、OPEN及真实准入 |
| `backend/src/cognitive_platform/shared/errors.py` | InternalCallError、InvalidSecurityContext、AuthorizationDenied；上下文及G1真实使用 |
| `backend/src/cognitive_platform/shared/security_context.py` | PrincipalKind/CallMode、不可变Principal/SecurityContext；G1和测试消费 |
| `backend/src/cognitive_platform/domains/g_governance/access_control.py` | AccessRequest/Grant、IdentityProvider/PolicyProvider、AccessControl.authorize；单元/契约测试直接消费 |
| `backend/tests/unit/test_security_context.py` | 19项身份技术表达、无效输入、后台/Service替代拒绝及不可变/安全表示 |
| `backend/tests/unit/test_access_control.py` | 41项默认拒绝、双主体逐方授权、资源/动作/范围、提供方异常及脱敏 |
| `backend/tests/contract/test_security_contract.py` | 9项实际G1公开接口消费者测试，非虚构A/B/C调用链 |
| 本报告 | 工程证据、逐项自检及人工审查输入 |

依赖方向为 G1→shared，测试→G1/shared；shared不依赖业务模块。G1提供方Protocol有真实代码调用及测试实现，没有无消费者业务Port。A/B/C无新增业务代码、无Repository/ORM/表/HTTP回环；不新增任何 `__init__.py` 或七套模板。

文档明确：A写统一身份/元数据/责任/通用生命周期，B写专业内容及原始TTL，A5是Mapping唯一配置权威，C2写派生运行配置，C1写专业资源登记并仅保存凭据引用。A→B、A5→C2、C2→C1无反向私库调用；资料流不等于反向代码依赖。

## 5. 实际安全行为与限制

AccessControl 默认两个提供方均为None，无法因调用方构造SecurityContext或source字符串获得信任。身份提供方须核验证据后返回上下文；测试使用仅在测试文件定义的对象同一性核验替身，没有生产适配或路由装配。

上下文检查 User、Application/Agent、Service及DIRECT/DELEGATED。代表用户时缺任一主体即不合法，Service不能替代User/Client。策略逐个检查每一必要主体对同一精确资源/动作的Grant，以及每方范围包含完整请求范围；拒绝并集扩大/部分成功，返回原请求约束。空/未知/可变范围不允许。集合是无解释的内部约束引用，不是生产行列权限授予或过滤算法。

提供方None、结果不合法、显式拒绝、异常和报告TimeoutError均拒绝。同步接口不包含外部调用取消/计时实现；实际挂起提供方的有界调用须在未来接入前另行设计验证。本次无外部提供方，不能据此声称已实现认证网络超时控制。

安全错误固定消息，不回传提供方异常，异常捕获块结束后再抛拒绝，测试实际检查cause/context及格式化异常无合成敏感标记；caplog无泄漏。身份、来源、资源及范围字段在repr隐藏。无凭据字段，无新增日志或审计存储；不能据此保证未来调用方主动序列化时自动脱敏。通用失败基类与安全拒绝可区分，未建立对外HTTP错误Schema。

## 6. 静态检查、实际命令与结果

执行前检查6份新增Python AST及导入链：源码仅标准库和shared，测试仅pytest/标准库及真实G1；无数据库、网络服务、文件写入。现有健康导入链为main→health/config/logging，未导入db。已只读检查已安装dotenv/main.py的 `_load_dotenv_disabled` 及load_dotenv，确认禁用分支在find_dotenv和文件打开之前返回。

每次测试包装器用项目 `.venv\Scripts\python.exe -B -` 从内存运行；子进程环境副本删除所有继承 `PYTEST_*` 和 `MYSQL_*`，设置 `PYTHON_DOTENV_DISABLED=1`、`PYTHONDONTWRITEBYTECODE=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`、`PYTHONPATH=<仓库>/backend/src`，并使用固定APP_NAME/LOG_LEVEL，不打印继承环境。未改本机环境文件。每个子进程使用：

```python
result = subprocess.run(args, env=child_env, capture_output=True, text=True, timeout=30)
```

实际pytest命令（第一条3个新增文件，第二条仅原健康测试）：

```powershell
.\.venv\Scripts\python.exe -B -m pytest backend/tests/unit/test_security_context.py backend/tests/unit/test_access_control.py backend/tests/contract/test_security_contract.py -v -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=
.\.venv\Scripts\python.exe -B -m pytest backend/tests/unit/test_health.py -v -p no:cacheprovider --noconftest --confcutdir=. --rootdir=. -c NUL -o addopts= -o log_file=
```

| 实际验证 | 收集/完成/通过/失败/跳过 | 耗时、退出及状态 |
|---|---|---|
| 新增单元+实际G1契约 | 69/69/69/0/0 | Python3.13.8、pytest9.1.1；pytest0.24秒、包装器1.026秒，退出0，PASSED |
| 健康首次受限进程 | 收集1；完成/通过/失败/跳过无法确认 | 30秒TimeoutExpired，无pytest汇总，BLOCKED；子pytest无最终退出码，包装器请求124，PowerShell工具返回1，不能当作断言失败 |
| 负责人批准后的正常本地PowerShell原样健康复测 | 1/1/1/0/0 | pytest0.42秒、包装器0.75秒，退出0，PASSED；原断言确认HTTP200及固定JSON |
| app导入与路由装配 | 不适用 | dotenv禁用的30秒受控子进程，退出0；iter_route_contexts确认恰好一个GET /health，endpoint归api.health；路径仅原健康及FastAPI文档路径，无新增业务路由，PASSED |
| 6份新增Python ast.parse | 6文件全部解析 | 项目python -B读取字节解析，无字节码，退出0，PASSED |
| tracked diff --check | 不适用 | 退出0；不将其当作未跟踪新文件完整审查，新增文件另行读取/AST/测试 |
| pip check | 不适用 | NOT_RUN，本次未改变依赖，无需重复依赖元数据验证 |
| A/B/C实际业务调用链 | 不适用 | NOT_RUN/NOT_APPLICABLE，业务用例尚不存在 |
| MySQL集成、全量、端到端、企业IdP、Ontop/Neo4j/文档权限PoC | 不适用 | 全部NOT_RUN；未访问数据库或启动服务 |

健康复测有1条既有Starlette关于httpx TestClient的弃用警告；未安装建议包、未变依赖。应用导入只输出既有普通初始化日志，无输入身份或凭据。合成异常标记仅用于测试断言，报告不包含真实秘密。

首次BLOCKED后立即暂停回归并告知负责人，通过会话取得“批准受控本地复测”，随后请求并获本地执行权限，仅原样复测该健康命令。正常本地复测成功后继续报告；具体受限环境根因仍NOT_VERIFIED，不沿用BE-01历史结果充当本次证据。

## 7. 第13章验收矩阵（工程自检，非正式验收）

| 序号/验收内容 | 执行/验证状态与事实 |
|---|---|
| 1 正式资料及BE-00/01阅读、路径差异 | COMPLETED，§2，BE-01实际V1.0.1路径已记录 |
| 2 Git起止、既有工作、无Git写 | COMPLETED，§3，47份既有项目文件SHA-256不变 |
| 3 仅授权文件、实际消费者、无模板 | COMPLETED，§4；9份新增，无__init__.py |
| 4 A/B/C职责/写权/输入输出/无环方向 | 文档COMPLETED，两份contracts；业务实现NOT_RUN |
| 5 公开协作、无Repository/ORM/表或HTTP回环 | 静态审查COMPLETED，§4；未编造业务链测试 |
| 6 三类身份、自报不可信 | 内部测试PASSED；生产身份NOT_RUN，§5/6 |
| 7 缺来源/身份/资源/范围/策略故障拒绝 | 内部测试PASSED；无默认提供方，§5/6 |
| 8 双身份及范围正反例 | 显式测试替身下PASSED，不代表生产授权 |
| 9 内部错误区分、不冻结HTTP、不泄密 | 内部异常/日志断言PASSED，§5；无新增日志/HTTP映射 |
| 10 单元+真实G1接口契约实际运行 | PASSED，69通过，退出0；其中19+41单元、9契约 |
| 11 原健康与app导入 | 获批本地复测PASSED；首次BLOCKED保留，§6 |
| 12 AST及环境/文件/服务纪律 | AST PASSED，§3/6；无依赖/环境/数据库操作 |
| 13 OPEN/DEFERRED/NOT_RUN保持 | COMPLETED，§2/5/6/8，不冻结算法/协议/API |
| 14 报告及BE-03/04/05交接 | 本报告与§8 COMPLETED；人工审查PENDING_APPROVAL |

## 8. 后续交接、风险及正式文档

| 任务 | 可复用 | 后续必须补齐 |
|---|---|---|
| BE-03 B1 | B专业写权/TTL权威、A→B公开规则、技术错误与上下文 | TTL包导入/解析/校验/版本、受控外部引用、真实专业读取接口及消费者契约测试；Semantica等验证另行授权 |
| BE-04 C1 | C1来源/资源/credential_ref边界、C2→C1、G1约束 | Data Source/Resource详细设计、存储和真实权限、凭据引用解析、实际访问点资源/数据范围与越权拒绝；db.py不能当作C1实现 |
| BE-05 A1/A2/A3 | 统一身份/元数据/责任权威、A3不等于G1授权、A→B规则 | 实际Service/表/API详细设计与审批、可信身份/G1、A/B真实契约测试；不得自动扩成A4/A5/A6 |

共同准入：实际受保护端点、C2/Ontop、图或文档检索开放前，必须核实可信生产来源、实际User与Client各自授权、目标资源和范围在真实访问点不可绕过地生效，并专项验证越权拒绝。条件不满足时保持不开放或拒绝。不得直接把本次测试身份/策略用作生产。

未解决：生产身份协议/可信来源、后台Agent、角色矩阵、真实范围下推、业务API/Schema、HTTP映射及版本兼容算法OPEN；真实安全/组件PoC NOT_RUN，WeKnora集成DEFERRED；受限测试挂起根因NOT_VERIFIED。未发现需改变正式设计权威的冲突。正式文档本次无需修改；未来关闭这些OPEN或开放真实接口时，负责人应按正式决策/修订登记流程同步设计、契约和专项验证记录。本次未自动启动BE-03/04/05。

禁止范围核对：main/health/config/db/logging、原健康测试、AGENTS/README/requirements、.env*、正式设计/BE-01/BE-02任务书、TTL/SQL、前端/部署/脚本均未修改；未读取真实.env、安装依赖、连接数据库、执行SQL/迁移、启停容器/服务或执行Git写命令。

**BE-02工程执行完成，待项目负责人审查**。

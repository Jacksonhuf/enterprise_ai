# INT-02-STEP02-ISSUE240-ABC-PROVIDER-REPORT

执行日期 2026-11-30（Asia/Shanghai）。**A/B/C 提供方工厂已实现，定向离线验证通过。团队装配、真实权限和联合查询仍待签认。** 本记录仅供 #240 提供方交付审核。

## 1. 起点、范围与证据

`C:\enterprise-cognitive-platform`，分支 `master`，起止 HEAD 均为 `5a1273af7dad5b77f52f96e32b9237c9b6a2a7f7`。与本地 `origin/master` 各领先 0，未核验远端实时 HEAD。开始暂存 0、未暂存 2、未跟踪 2。既有 2 个 #239 修改和 2 份报告的路径与指纹见第 6 节。

决策依据包括正式业务/产品/技术基线、A/B/C 交接指南、BE-02/08/09/10/11/12/13/13-1 及当前源码。已使用本地 STEP01 提供方、#239 报告和本会话 STEP01 团队结论。任务附件没有另附团队报告全文，团队 `main@804ac43` 仅为同事反馈快照，未在本轮核验。A/B/C+D/E 同进程方向已明确，正式宿主、入口及 Go F/G 长期定位仍由 #199 签认。 [正式索引](../../00_current_project_baseline_index.md) · [A/B/C 交接指南](../handoffs/ABC_module_integration_guide.md) · 本地 `INT-02-STEP01-ABC-PROVIDER-REPORT.md` · [#239 报告](INT-02-STEP02-ISSUE239-ABC-REPORT.md)

## 2. 实际工厂、最小消费字段与 STEP01 差异

`cognitive_platform.abc_provider.build_abc_providers(...) -> AbcProviders` 组装现有 A123、A5、A6、B1、C1 及可选 B2/B3 Service，由现有 MySQL 仓储、A4 投影、B1/A6 审核、`SearchSources` 和 `FormalReferences` 提供依赖。C2 保持真实 `PublicDependencies`、`OntopAdapter`、`MySQLRuntimeRepository` 和 `C2Service` 路径。真实构造器在离线环境下用禁止连接的工厂实测，可完成组装。连接仅发生在后续有关操作，宿主仍拥有注入资源的生命周期。 [实现](../../../backend/src/cognitive_platform/abc_provider.py#L155) · [实际装配](../../../backend/src/cognitive_platform/abc_provider.py#L218)

| 构造输入 | 参数与边界 |
|---|---|
| 必需连接工厂 | `connections=AbcConnections(a123,a4,a5,a6,b1,c1,c2)`，每域独立惰性连接。 |
| 必需授权和专业端口 | `identity_provider`、`policy_provider`、`discovery_scope`、`reviewer_verifier`、`structure_reader`、`resource_readiness`。行为取自现有 G1、A4、A6、A5、C1/C2 契约。 |
| 必需运行和回执端口 | `deployment_resolver`、`confirmation_authority`、`scope_authority`、`audit_port`、`c2_limits`。分别负责部署绑定、已有激活确认、请求级事实范围、审计回执和能力限额。 |
| 可选 | `version_compatibility` 为 A6 解析提供确切执行兼容，`annotation_verifier` 为 B1 标注，`cursor_key` 为增强搜索。`B2Dependencies(connect,reviews)` 装配 TERM/METRIC/RULE。`B3Dependencies(connect,method_reviews,reviews,resource_effectivity,reference_compatibility)` 基于已配 B2，覆盖五类版本化正文和所需引用证明。 |
| 构造及调用失败 | 缺实参、缺必要方法或错误类型抛 `TypeError`，不合法组合和密钥抛 `ValueError`。运行时认证、授权、范围、撤销、版本、配置、组件和审计保持既有失败语义。 |

| 可调用入口 | 稳定字段和实际供给 |
|---|---|
| `a4.discover(evidence,query=DiscoverQuery())` | `items/next_after`，增强发现可携带 `exact_reference/next_cursor`。 |
| `a4.get_context(evidence,asset_id,*,level=SUMMARY,view=CONSUMER,exact=None)` | B1 包级精确 `SUMMARY` 请求的关键字段为 `asset_id/version/digest/activation_revision`。返回授权 `asset`、`level`，精确读另返回 `exact_reference`。 |
| `a4.get_context_bundle(evidence,query: ContextQuery)` | `STANDARD` 正式正文读取。B1 由原包索引和专业适配给出包/单元与可见结构。B2 用生效修订的现有专业读取，B3 用精确摘要和引用裁剪。既有管理 `get` 不作为工厂公开消费入口。缺专业装配、审核或必要引用时隐藏或拒绝。B2.4/2.5、图/文档运行查询、A5 普通关联投影及 BE-08 执行引用不在本工厂首轮范围。 |
| `resolve_effective(evidence,asset_id,*,dependency: ConsumerDependency)` | 原 A6 授权执行版本解析，返回绑定专业键、审核引用、生效修订和摘要的 `AssetVersion`，无精确兼容证明返回 `VERSION_INCOMPATIBLE`。 |
| `authorize(evidence,request: AccessRequest)` | 按双身份或获准的直接身份验证 action/resource/scope，成功返回原请求，失败为 `AuthorizationDenied`。C2 事实范围另由 `ScopeAuthority` 核验。 |
| `c2_status(evidence,key,*,ref=None)` | 受权状态读，`RuntimeKey(asset_id,mapping_id)` 定位，获取当前确切 ACTIVE `ConfigRef(key,revision,digest)`。 |
| `c2_query.execute_semantic_query(evidence,QueryRequest)` | `QueryRequest(config,call_id,query)`，首轮 `Query(object_item,field_item,subject?,limit?)`。成功 `QueryResult(status,call_id,config,scope_ref,rows,has_more)`，`rows` 为 RDF 术语，失败抛契约错误。 |

相对 STEP01 草案，实际导出收窄为 A4 读取视图和 C2 查询视图，另提供授权、确切状态和 A6 解析的具名调用，并显式注入 A4 投影、专业搜索及可选专业审批。A4 既有 Router 参数类型改成读取 Port，路由和默认依赖行为沿用现有实现。独立 `main:app`、C2 私有部署生命周期和本机工作台均未更改。 [返回类型](../../../backend/src/cognitive_platform/abc_provider.py#L117) · [A4 读取 Port](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py#L177) · [A4 请求依赖](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py#L23)

## 3. 实际交付文件

| 路径 | 内容 |
|---|---|
| [abc_provider.py](../../../backend/src/cognitive_platform/abc_provider.py#L155) | 工厂、构造端口和消费集合。 |
| [a4_model.py](../../../backend/src/cognitive_platform/domains/a_assets/a4_model.py#L177) 与 [a4_rest.py](../../../backend/src/cognitive_platform/domains/a_assets/a4_rest.py#L23) | 窄化 Router 服务类型以接受读取实例。 |
| [新增契约](../../../contracts/INT-02_abc_provider_composition_contract.md#L5) | 工厂生命周期、导出与失败边界。沿用业务契约。 |
| [交接说明](../handoffs/INT-02_abc_provider_integration.md#L5) | 全部构造依赖、入口、[A4 宿主挂载](../handoffs/INT-02_abc_provider_integration.md#L33) 和 [D2 一跳示例](../handoffs/INT-02_abc_provider_integration.md#L62)。两个 Python 示例均已编译，挂载和一跳函数已用离线实例调用。 |
| [离线脚本](../../../scripts/poc/int02/verify_abc_provider.py#L62) · [合成夹具](../../../backend/tests/fixtures/int02_provider.py#L106) · [专项契约测试](../../../backend/tests/contract/test_int02_abc_provider.py#L32) | 以真实工厂校验 A4 和 C2，测试护栏限制外网和 MySQL 连接。 |
| 本报告 | 验收、分工、选择性提交清单与 #240 评论草稿。 |

## 4. 执行验证

解释器 `.venv\Scripts\python.exe`，版本 `3.13.8`。测试前检查有权执行的指定文件，仓库未发现适用 conftest。`offline_only()` 阻止 dotenv 搜索/读取、MySQL connect 和外部 socket 操作。仅 Windows 标准库的 `socketpair` 内部唤醒可用。第三方 pytest plugin 自动加载和缓存 provider 均关闭。依据合成存储、RDFLib 内存 SPARQL、httpx MockTransport 和进程内 ASGI，无监听业务服务。合成端口和仓储仅在测试及脚本路径使用。

| 执行项 | 实际结果 |
|---|---|
| `python -B -m scripts.poc.int02.verify_abc_provider` | 退出 0。验证导入未加载项目配置、真实装配、A4 带可信证据的包级 SUMMARY/404，C2 两组互斥一跳、授权空集和拒绝。 |
| 定向新增契约测试 | 退出 0。26 通过、0 失败、0 跳过。覆盖真实构造不连库、依赖缺失、两工厂身份隔离、默认 A4 两个 503、精确资产读、错版本、审核撤销、停用、B1/B2/B3 受权正式定义、B2 草稿隔离和 A6 确切执行证明。 |
| 新增工厂 C2 负测 | 包含在 26 项里。核验 ACTIVE、实际 call_id、scope_ref、RDF URI、has_more、源目标约束，拒绝缺身份、缺范围、过期、错请求、无目标约束、未证明下推、错误或未激活配置、回包前撤销和审计回执错配。已授权的空集成功。 |
| 既有相关回归 12 文件 | 退出 0。199 通过、0 失败、0 跳过。包含独立 G1、A4、C2、B2/B3，既有 C2 的伪造范围、目标越界回包、候选激活审计不匹配等测试。 |
| 静态及文档 | 退出 0。在内存编译新增及修改 Python，检查工厂导入方向、新文件行尾空白及 Markdown 链接。文档两个 Python 示例的挂载及 Query 调用验证通过。`git --no-optional-locks diff --check` 退出 0。已知 Git LF 转换提示与 Starlette TestClient 弃用提示保留。 |

专项启动初次受 Windows asyncio 内部套接字对护栏阻断，修正为仅允许标准库内部唤醒。合成夹具初始有描述字段、仓储锁参数及正文断言三处不符真实接口，已修正测试数据和预期。首次新增 pytest 为 24 通过、1 失败，最终复跑为 26 通过。未放宽业务服务判权或引入新依赖。

### 实际测试入口

~~~powershell
$env:PYTHONPATH = (Resolve-Path .\backend\src).Path
& .\.venv\Scripts\python.exe -B -m scripts.poc.int02.verify_abc_provider
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
@'
from scripts.poc.int02.verify_abc_provider import offline_only
with offline_only():
    import pytest
    raise SystemExit(pytest.main(["-q", "-p", "no:cacheprovider", "backend/tests/contract/test_int02_abc_provider.py"]))
'@ | & .\.venv\Scripts\python.exe -B -
~~~

既有回归用相同守护命令，文件参数如下。

- `backend/tests/unit/test_access_control.py`
- `backend/tests/unit/test_security_context.py`
- `backend/tests/unit/test_be09_a4_service.py`
- `backend/tests/unit/test_be10_c2_runtime.py`
- `backend/tests/unit/test_b32_definition.py`
- `backend/tests/contract/test_security_contract.py`
- `backend/tests/contract/test_be09_a4_contract.py`
- `backend/tests/contract/test_be10_c2_contract.py`
- `backend/tests/contract/test_be11_contract.py`
- `backend/tests/contract/test_be12_discovery_contract.py`
- `backend/tests/contract/test_be13_context_contract.py`
- `backend/tests/contract/test_be131_b3_contract.py`

实际 MySQL/Ontop、G1/G2 企业提供方、真实 SQL 下推、跨线程超时/取消、统一宿主、D/E 转换及 #239 MySQL 8.0.46 导入均为 `NOT_RUN / NOT_VERIFIED`。真实联合验收为 `BLOCKED`，等待负责人提供正式依赖。未运行全量测试、集成测试、e2e、启动或迁移。

## 5. 对端交付及下一次验收

| 责任 | 下一步交付及签认 |
|---|---|
| A/B/C | 交付上述源码、契约、测试、脚本、文档。后续按独立 Git 授权提供实际提交 SHA，经团队批准的 subtree 同步。 |
| D/E | 注入 `QueryProvider` 和状态读，D1 消费授权 A4/A6 精确资产，D2 负责一跳 IR 映射、ACTIVE ConfigRef、唯一 call_id、RDF/空集/分页/错误转换，D3 保存实际配置和 scope_ref。不能将客户端 principal_context 作为受信证据，不静默放宽过滤。 |
| F/G | G1 签发/撤销双身份和绑定完整 C2 请求的源/目标 Scope，补决策关联与应用范围。G2 提供必要审计的持久回执、授权读回与对账。BE-08 Reader 仅固定场景。 |
| 宿主与环境 | #199 确定正式入口和生命周期。挂 A4 Router 一次并注入请求证据。环境批准目标实例、事实/元数据库、正式 Mapping 和 ACTIVE 配置、独立只读 Ontop 及实际下推证据。#239 是使用该种子的洁净环境准备依赖，与本工厂离线验收无关。 |

正式联验应覆盖同一宿主两个真实委托主体下的 A4 精确 SUMMARY、无权/撤销/错版本拒绝，D2 单边实际执行、两端 SQL 下推、授权空集与互斥越权区别，缺失范围/到期/错绑/撤销、配置失效和故障。核查同次 `call_id/config.ref/scope_ref`、D3 证据和必要 G2 事件，激活回执另与提交指针对账。Scope 和审计的正式接线需在真实数据查询前完成，团队消费错误映射、重试和去重仍待签认。

## 6. Git 差异与选择性提交清单

结束暂存区为空，4 个未暂存文件、9 个未跟踪文件，其中既有改动及报告占 2 个未暂存、2 个未跟踪。结束 HEAD 与起点相同。以下路径是未来审核后可选择的范围，本轮没有暂存或提交。

**#239 独立清单和隔离证据**

| 任务前已有文件 | 起止相同 SHA-256 |
|---|---|
| `scripts/data_setup/mysql/create-database.sql` | `54e2283cefea2c4dd2166727d830128db1de9ee86d5c233a077831bf1a80c882` |
| `scripts/poc/abc_val/scenario.py` | `9ec14d7f95c03ec6b1d25a41cdb69ef454e918318900da302e25d0e777056fea` |
| `docs/development/reports/INT-02-STEP02-ISSUE239-ABC-REPORT.md` | `cc9e67f75e672252412f2ed3e4a9e78652e33e951286ef1873ed2b7e7f18be3d` |
| `docs/development/reports/INT-02-STEP01-ABC-PROVIDER-REPORT.md`（上一步独立文档） | `0c8cf67f88cf4d305bf6fc217bef5d6b7404a0147405d1d5328aaa6851a56c9d` |

#239 选择性范围限前三项。STEP01 报告保持独立。

**#240 独立清单**

- `backend/src/cognitive_platform/abc_provider.py`
- `backend/src/cognitive_platform/domains/a_assets/a4_model.py`
- `backend/src/cognitive_platform/domains/a_assets/a4_rest.py`
- `backend/tests/contract/test_int02_abc_provider.py`
- `backend/tests/fixtures/int02_provider.py`
- `scripts/poc/int02/verify_abc_provider.py`
- `contracts/INT-02_abc_provider_composition_contract.md`
- `docs/development/handoffs/INT-02_abc_provider_integration.md`
- `docs/development/reports/INT-02-STEP02-ISSUE240-ABC-PROVIDER-REPORT.md`

## 7. 可直接复制到 #240 的评论草稿

> **工厂。** A/B/C 已本地实现 `cognitive_platform.abc_provider.build_abc_providers(...) -> AbcProviders`。宿主显式注入惰性域连接、身份、授权、正式证明和组件端口，并按请求通过现有 `A4Request` 交接可信 evidence。A4 默认 503 行为保留，C2 提供同进程 QueryProvider。新增离线 26 项、既有定向回归 199 项均通过，未完成真实环境联验。
>
> **字段和 Service。** A4 提供 Discover 和精确 Context，关键字段为 asset_id、version、digest、activation_revision。已装配正式审批的 B1/B2/B3 通过 A4 Bundle 读定义，A6 提供确切执行版本解析，AccessControl 提供 action/resource/scope 判权。C2 先授权解析 ACTIVE ConfigRef，调用 QueryRequest(config,call_id,query)，回传 RDF rows、has_more、实际 config.ref 和 scope_ref。
>
> **IR 责任。** D/E 负责把受支持的一跳结构化任务译为已登记 object_item、field_item 及可选受限 subject/limit，固定确切配置并生成单次调用 ID。请签认状态及错误转换、D3 证据字段、调用去重与重试。G1/F/G 提供真实双身份、决策关联、绑定完整请求的源/目标有界范围与撤销，G2 提供必要审计回执。对这些前置缺口使用失败关闭。
>
> **负责人和提交。** 请确认 A/B/C 提供方、D/E 消费方、F/G 权威、宿主与环境负责人。待本地审核、独立提交和 subtree 同步后补实际 SHA/PR 及通知同事。请一并签认 #199 宿主、G1 Scope 契约及首轮真实环境。#240 当前为提供方本地完成、联合验收待执行。

# INT-02 A/B/C 提供方接入说明

A/B/C 工厂及离线验证已实现。团队统一宿主、Go F/G 定位和正式路由所有权由 #199 签认。真实跨模块装配和联合验收为 `PROPOSED / PENDING_PEER_CONFIRMATION`。本方权威为 [装配契约](../../../contracts/INT-02_abc_provider_composition_contract.md) 与 [源码](../../../backend/src/cognitive_platform/abc_provider.py)。

## 导入与注入

宿主安装/装载仓库现有依赖并将 `backend/src` 加入 Python 导入路径。进程级显式构造一次组件。连接工厂按域使用独立权限，仓储按操作开启及关闭连接。C2 元数据事务处理实际配置和失效指针，Ontop 另用批准的只读事实访问身份。部署、迁移与数据准备通过已批准的环境流程完成。工厂不持有宿主资源的关闭责任。

| 要求 | 参数和约定 |
|---|---|
| 域连接 | `AbcConnections(a123, a4, a5, a6, b1, c1, c2)`。每项为 `() -> MySQLConnectionAbstract`，分别供 A123、A4 派生投影、A5、A6、B1、C1 和 C2。 |
| 受信身份与操作许可 | `identity_provider.authenticate(evidence) -> SecurityContext \| None`，`policy_provider.grant(principal, request) -> Grant \| None`。C2 查询要求 User + Application/Agent 委托。 |
| A4 目录和审核 | `discovery_scope.asset_ids(evidence, view) -> tuple[str, ...]`，有界且经过授权。`reviewer_verifier.verify(ReviewClaim) -> ReviewerAuthorization` 核对 B1 最新审核及审核时授权。 |
| 关系结构与资源效力 | `structure_reader.read(evidence, ref) -> RelationStructure \| None`，`resource_readiness.resource(evidence, ref) -> str \| None`。证据绑定正式 C1 来源/资源和修订，结构核验包括物理对象、列与版本。 |
| Ontop 部署及确认 | `deployment_resolver.resolve(configuration, connection) -> Deployment \| None`，绑定 OBDA/TTL、连接摘要、实例、验证、只读身份和范围证明。`confirmation_authority.verify(evidence, config, expected_current, confirmation)` 为现有激活授权接缝，消费方仅获查询与状态读。 |
| 事实范围和审计 | `scope_authority.resolve(evidence, context, request) -> Scope \| None`。真实提供方核验主体、完整请求、期限、源/目标 IRI 及撤销。`audit_port.record(evidence, event) -> AuditReceipt` 返回相同事件及持久引用。 |
| C2 限额 | `c2_limits=Limits(timeout, rows, response_bytes, max_offset, scope_iris)`，由宿主确定。 |
| 可选 A6 和增强 A4 | `version_compatibility.check(evidence, dependency, version)` 给确切执行兼容证明。省略时 A6 有效版本消费解析返回 `VERSION_INCOMPATIBLE`。`cursor_key` 至少 32 字节，启用增强 Discover。`annotation_verifier.effective_revision(evidence, key, digest, iri)` 启用 B1 受信标注。投影维护未导出。 |
| 可选 B2 | `B2Dependencies(connect, reviews)`，审核端口 `reviews.read_approval(evidence, B2Reference) -> B2Approval \| None`。提供 TERM/METRIC/RULE 的正式摘要及 Bundle 定义，专业管理和草稿读取由原服务承担。 |
| 可选 B3 | 本装配要求同时配置 B2。`B3Dependencies(connect, method_reviews, reviews, resource_effectivity=None, reference_compatibility=None)`。连接指向 BE-13-1 共用版本存储。B3.2 使用 `method_reviews.read(evidence, object_id, revision, digest)` 返回 `MethodApproval`，其他四类使用 `reviews.read(evidence, B3Reference)` 返回 `B3Approval`。`resource_effectivity.read(evidence, resource_id)` 给 C1 正式资源证明，`reference_compatibility.read(evidence, declared, effective)` 给引用升级证明。缺少必需引用或证明时关闭。 |

构造和挂载示例中的方法由宿主提供。`verified_evidence` 从已经完成认证或委托核验的服务端请求上下文提取不透明证据。接入方不得直接信任客户端自报的 header、body 身份、`principal_context` 或范围。已有 `cognitive_platform.main:app` 可独立开发，A4 Router 原默认关闭。

~~~python
from collections.abc import Callable

from fastapi import FastAPI, Request

from cognitive_platform.abc_provider import AbcProviders, build_abc_providers
from cognitive_platform.domains.a_assets.a4_rest import A4Request, a4_request, router


def attach_a4(app: FastAPI, providers: AbcProviders, verified_evidence: Callable[[Request], object]) -> None:
    app.include_router(router)

    def trusted_request(request: Request) -> A4Request:
        return A4Request(providers.a4, verified_evidence(request))

    app.dependency_overrides[a4_request] = trusted_request


def build_for_host(app: FastAPI, verified_evidence, **approved_dependencies) -> AbcProviders:
    providers = build_abc_providers(**approved_dependencies)
    attach_a4(app, providers, verified_evidence)
    return providers
~~~

在宿主装配阶段调用一次 `build_for_host`。仅使用本文件下方的离线示例验证本轮接线。默认缺依赖时两条 A4 GET 返回 503，有装配的不可见或无权访问返回 404。探活不代表可业务查询。本机 ABC-VAL 不参与正式宿主装配。

## D1、D2 与 D3 消费

- D1 将获准的精确引用中的 `asset_id/version/digest/activation_revision` 固化为确切读引用。包级 B1 精确 SUMMARY 可走 GET Context 或 `a4.get_context`。正式正文用 CONSUMER STANDARD Bundle，B2/B3 须启用上述依赖。A6 `resolve_effective(..., dependency=...)` 进一步核验精确执行兼容。业务审核或有效版本撤销可使读取拒绝。
- D2 先把受信任务依赖映射为已签认的 `RuntimeKey` 和 A5 item。仅将一个正式 B1 类和单关系的子集译为 `Query`，并固定此调用授权读到的 ACTIVE `ConfigRef`。可选唯一主体 IRI `subject` 只用于收窄。多字段、多跳、无法表达的条件、自由语句和任意聚合均应拒绝。现有 C2 支持的其他形状以 [BE-10](../../../contracts/BE-10_c2_runtime_provider_contract.md) 为准。
- `call_id` 每次 C2 调用独立分配并关联 D execution/step。`scope_ref` 来自受信提供方，应与本次授权记录和实际 `config.ref` 对账。源/目标范围、期限、撤销和部署下推证明是执行前置。成功的 RDF 行中的 `subject/value` 是 `TermValue`，保留 URI/字面值种类、datatype、language。D/E 自行签认转换为空集、部分及成功结果和错误码的规则。失败不交付数据，已授权的 `OK` 空集可转 `EMPTY`。`has_more` 表明分页未尽。调用去重、重试未冻结。
- D3 保存实际 `call_id/config.ref/scope_ref` 和受准的结果证据。现有 C2 AuditPort 处理激活与应审计拒绝，生产 G2 用事件、回执、已提交指针和 D3 对账，读取独立授权。通用 C2 成功没有新增审计事件。BE-08 固定计数及其证据 Reader 保持独立。证据保存失败与业务重执行分开处理。

~~~python
from cognitive_platform.abc_provider import AbcProviders
from cognitive_platform.domains.c_resources.c2_model import C2Error, Query, QueryRequest, QueryResult, RuntimeKey


def execute_one_hop(
    providers: AbcProviders, evidence: object, key: RuntimeKey, call_id: str,
    object_item: str, field_item: str, *, limit: int, subject: str | None = None,
) -> QueryResult:
    status = providers.c2_status(evidence, key)
    if status.status != "ACTIVE":
        raise C2Error("CONFIG_NOT_ACTIVE")
    request = QueryRequest(
        config=status.ref,
        call_id=call_id,
        query=Query(object_item=object_item, field_item=field_item, limit=limit, subject=subject),
    )
    result = providers.c2_query.execute_semantic_query(evidence, request)
    if result.call_id != call_id or result.config.ref != request.config:
        raise C2Error("DEPENDENCY_MISMATCH")
    return result
~~~

C2 `AuthorizationDenied`、`QUERY_DENIED`、`SCOPE_UNENFORCEABLE`、`SCOPE_RESULT_MISMATCH`、配置失活/漂移及组件、审计故障保留 [BE-10 错误语义](../../../contracts/BE-10_c2_runtime_provider_contract.md#L44)。调用同步适配在运行事件循环的线程之外执行，异步宿主可用自己的工作线程边界。真实线程恢复、截止时间联动和取消仍待验证。

## 本地离线验证

Windows PowerShell 在仓库根目录运行，使用已安装 `.venv`。脚本复用 `backend/tests/fixtures/int02_provider.py` 的合成仓储、受信对象和进程内 SPARQL 传输，实际构造并调用生产服务。A4 走 ASGI TestClient，C2 走 httpx MockTransport 和内存 RDFLib，不起业务监听器。验证护栏阻止 dotenv 搜索、MySQL 连接和外部 socket 操作。Windows 上标准库 `socketpair` 仅用于 asyncio 内部唤醒。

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

## 对端交付与联合验收

| 负责人角色 | 交付 |
|---|---|
| D/E | 注入 QueryProvider 和授权状态读取，D1 校验精确资产，D2 负责支持形状的 IR 转换和调用关联，D3 落地确切配置、范围和证据。 |
| F/G | 交付可信身份、申请与委托、上下文授权和真实行范围、撤销，以及 G2 持久回执与对账。空义务、无法落实的范围或缺少可信证明拒绝。 |
| 宿主 | 签认运行入口和配置生命周期。在现有统一进程装配 A4 Router 一次并提供请求依赖，保留隔离开发入口。 |
| 环境 | 批准真实环境与两组互斥身份，准备正式生效 B1、正式 A5 Mapping、C1 确切资源及独立只读 Ontop 绑定，提供实际源/目标 SQL 下推证据。 |

另获环境授权后，核对 A4 包级精确 SUMMARY、错引用、审核/资产停用和不可见。D2 在同一宿主发起一跳，关联两主体各自的 `call_id`、确切 ACTIVE ConfigRef、G1 `scope_ref`、返回行和实际 SQL。覆盖授权空集、互斥越权、缺身份或范围、错绑、到期、撤销、配置失效、无下推和审计故障，最后对账 D3、G2 和 C2 的真实回执。离线结果限提供方功能。

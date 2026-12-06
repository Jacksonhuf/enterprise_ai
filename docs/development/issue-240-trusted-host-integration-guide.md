# #240 · A/B/C 受信宿主接入指南

本指南使用现有受信宿主和 INT-02 工厂。通用接缝为装配代码和公开 Port。仓库内的 WeKnora 适配器是受限预生产实例，实际部署地址、正式 IdP/G1 授权及 B2/B3/C1 权威配置待负责人确认。 [INT-02 工厂契约](../../modules/ontologymodel/contracts/INT-02_abc_provider_composition_contract.md) [A4 消费契约 v1](../../modules/ontologymodel/contracts/a4.context-bundle.consumer.v1.md)

## 装配与启动

1. 受信适配器实现 `build_bindings(settings) -> TrustedHostBindings`。调用已有 `build_abc_providers(connections=AbcConnections(...), ...)` 构造一组 `AbcProviders`，通过 `TrustedHttpRuntime.a4_evidence(request)` 为每次 HTTP 请求注入不透明证据，另注入 authoring 专用的 `verify_bearer` 和宿主 `readiness`。连接由宿主按域提供惰性工厂。启动前由运维确认迁移、数据库账户、正式审核和运行绑定。
2. HTTP 宿主入口为 `cognitive_platform.trusted_host:app_from_env`。在获准环境使用私有或回环监听，由 TLS 反向代理发布。下面端口为本地启动示例，实际地址待定。先用 `GET /health` 查进程，再用 `GET /readyz` 查宿主。启用 C2 的现有预生产适配器使用共享 readiness。

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend\src).Path
python -m uvicorn cognitive_platform.trusted_host:app_from_env --factory --host 127.0.0.1 --port 18082
```

3. 进程内宿主直接复用自身同一组 `bindings.providers`，将当前已经建立的受信证据交给 `a4`、`c2_status` 和 `c2_query`。D/E 当前有 `c2_inproc.configure(providers)` 和请求级 `evidence_var` 接缝，正式 D/E 宿主接入与绑定由 #391 负责。也可使用下文 HTTP 接缝，传输选择由部署负责人确认。 [受信宿主实现](../../modules/ontologymodel/backend/src/cognitive_platform/trusted_host.py#L147) [D/E 进程内接缝](../../ontoexec/app/c2_inproc.py#L22)

### 已有配置名

| 层次 | 配置 |
| --- | --- |
| 受信工厂 | `TRUSTED_HOST_ADAPTER` 是实际提供方的 `module:callable`，另设 `TRUSTED_HOST_ENV`、`MYSQL_DATABASE`、`TRUSTED_HOST_ISSUER`、`TRUSTED_HOST_AUDIENCE`。正式 JWKS 模式使用 `TRUSTED_HOST_IDENTITY_MODE=jwks` 和 HTTPS `TRUSTED_HOST_JWKS_URL`。该设置由适配器用于验证，验证实现由正式 IdP 集成提供。 |
| 现有预生产示例 | `TRUSTED_HOST_ADAPTER=cognitive_platform.weknora_preprod_host:build_bindings`、`TRUSTED_HOST_ENV=preprod`、`TRUSTED_HOST_IDENTITY_MODE=weknora-local`。MySQL 配置为 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_DATABASE`、`ABC_APP_USER`、`ABC_APP_PASSWORD`。受管文件由 `WEKNORA_ENV_FILE`、`WEKNORA_DB_PATH`、`ABC_PREPROD_POLICY_FILE`、`ABC_PREPROD_APPROVAL_FILE` 指向，身份与签名材料只通过既有凭据渠道注入。 |
| 预生产 C2 | `ABC_C2_MANIFEST_FILE` 选择现有的一份精确活动配置及部署绑定。可按部署职责单列 `ABC_C2_MYSQL_USER` 和 `ABC_C2_MYSQL_PASSWORD`，沿用现行适配器的缺省行为。manifest 和授权名单应由负责人确认。 |
| 现有 D/E 设置 | HTTP 方式使用 `DE_A4_MODE=abc` 与 `DE_A4_URL`，C2 使用 `DE_C2_MODE=http` 与 `DE_C2_URL`。同进程方式使用 `DE_C2_MODE=inproc`，签入和请求级证据仍由 D/E 宿主对接。真实地址均待定。 |

### 最小正式权威端口

| Port | 负责人和最小要求 |
| --- | --- |
| `IdentityProvider.authenticate(evidence)`、`PolicyProvider.grant(principal, request)`、`DiscoveryScope.asset_ids(evidence, view)` | G1 与宿主验证签发方、有效期及撤权，绑定 tenant、真实 User 和 Application/Agent。逐主体与 action/resource/scope 校验。候选集取双方发现权限、实际应用范围及 A123/A6 权限交集，最多 32 个；无法完整表达时关闭。预生产仅承认配置中的 CONSUMER 范围。 |
| `ReviewerAuthorizationVerifier.verify(claim)` | B1 审批权威。证明必须绑定同一专业键、摘要、审核修订及时间，且为 ALLOW。A4/C2 随后要求审核三元组 `(digest, review_revision, review_ref)` 与 A6 生效事件完全一致。预生产校验实际 B1 审核行及独立审批文件，文件可显式提供 `review_revision`，旧文件仅适用于首次审核。 |
| `B2Dependencies` / `B3Dependencies` | B2 使用 `reviews.read_approval(evidence, B2Reference)`。B3.2 用 `method_reviews.read(evidence, object_id, revision, digest)`，其余 B3 用 `reviews.read(evidence, B3Reference)`。通过 B2/B3 对应域的连接工厂读取正式专业版本。C1 正式有效性经 `resource_effectivity.read(evidence, resource_id)` 提供，确切 C1 修订与有效代次必须匹配。兼容跟随须有 `reference_compatibility.read(evidence, declared, effective)` 的证明。现有预生产适配器还未装配这些正式审批和有效性来源。 |
| `structure_reader.read`、`resource_readiness.resource`、`deployment_resolver.resolve` | 由 C1/专业部署权威确认精确资源结构与就绪。部署解析必须绑定实际配置、连接身份、摘要和已验证范围保障。禁止用占位证明替代。 |
| `confirmation_authority.verify`、`scope_authority.resolve`、`audit_port.record` | 配置确认适用于现有控制面激活，运行宿主仅按已确认配置供给。查询 Scope 按本次完整 `QueryRequest` 和双身份生成，含约束、过期时间与引用。审计回执绑定实际事件。预生产使用有限清单供给范围，和正式 G1/G2 对账的验收仍待完成。 |
| `ExecutionReferences.read(evidence, version)`、`version_compatibility.check/proof_ref` | BE-08/09/10 的独立受信执行依赖。读取以同一证据核对实际生效 A6 专业版本、授权且新鲜的活动配置、正式依赖快照、绑定以及兼容证明。预生产额外将活动配置和依赖摘要与获准 manifest 比对。 [BE-08](../../modules/ontologymodel/contracts/BE-08_abc_integration_version_consumption_contract.md) [BE-09](../../modules/ontologymodel/contracts/BE-09_a4_discovery_context_contract.md) [BE-10](../../modules/ontologymodel/contracts/BE-10_c2_runtime_provider_contract.md) |

## 请求与字段归属

### A4 供给

- `GET /api/a4/assets` 从同一宿主获取获权候选。允许的组合请求使用 `POST /api/a4/context-bundle` 与 v1 消费契约，服务端保留正式 Exact。
- 受信执行消费者使用已有 `GET /api/a4/assets/{asset_id}/context?level=EXECUTION_CONTEXT&version=...&digest=...&activation_revision=...`；亦可调 `providers.a4.get_context(evidence, asset_id, level=ContextLevel.EXECUTION_CONTEXT, exact=exact)`。具有精确证明时接口状态为 `COMPATIBLE`，D/E 可按现有适配解释为 READY。配置缺失或不可证明时，已授权读取可返回 `{"status":"NOT_READY","references":null}` 的执行段。主资产无权或 Exact 已失效时按现行契约返回 404；宿主或必要权威不可用时按接口返回 503。
- F/G 保留知识版本和业务 IRI，将带 `untrusted` 的业务文本作为工具数据处理。受信执行引用、完整 Mapping、ConfigRef、Scope 及回执由服务端权威流转。

### A5 与 C2

| 字段 | 来源与用法 |
| --- | --- |
| B1/A6 Exact | 由 A4 返回 `version,digest,activation_revision`，语义单元可含 `iri,semantic_kind,annotation_revision`。验证正式版本和业务语义。 |
| `mapping_id` 与 Mapping 修订 | `mapping_id` 是 A5 正式 Mapping 标识。该标识下由 `A5Service.get_effective_revision` 取得发布修订，`derivation_input` 在受信域校验 B1/C1 并提供派生输入。Mapping ID 与修订分别核对，执行侧持有的 `mapping_version` 必须确定语义后才能映射。 |
| `object_item` / `field_item` | 来自已选的 A5 正式发布中的 `item_id`。按 B1 IRI、正式类型及根/字段关系匹配。B1 IRI 作为语义输入，专业查询使用正式 item ID。对未知或歧义候选保持拒绝，通用选择接缝由 #391 与 A5/C2 协商。 |
| `RuntimeKey` / `ConfigRef` | 可信消费者在得到 `asset_id,mapping_id` 后调用 `providers.c2_status(evidence, key)`，使用当前 `ACTIVE` 配置的键、修订、摘要。使用历史读取入口得到的配置只能用于治理对账。 |
| 执行回执 | 同进程结果包含 `call_id,config,scope_ref,rows,has_more`。当前 C2 HTTP 成功体包含 `rows,row_count,columns,meta.config,meta.scope_ref,meta.duration_ms` 等，call ID 在请求中提供，HTTP 响应当前不回填 call ID 或分页标志。D3/G2 按真实配置、范围、关联请求和证据另行对账。 |

受信 C2 HTTP 请求 `POST /c2/v1/semantic-query` 示例如下。字段为合成值，部署时由正式依赖填充。

```json
{
  "query_ir": {
    "config": {
      "key": {"asset_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "mapping_id": "published-mapping"},
      "revision": 2,
      "digest": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    },
    "call_id": "example-step-1",
    "query": {"object_item": "approved-class-item", "operation": "COUNT"}
  }
}
```

成功例结构为 `{"rows":[{"count":"2"}],"row_count":1,"columns":["count"],"meta":{"config":{...},"scope_ref":"approved-scope","duration_ms":3,"generated":{...}}}`。无委托或查询范围失效时分别可见 `403 {"error":{"code":"AUTHORIZATION_DENIED"}}`、`403 {"error":{"code":"QUERY_DENIED"}}`。共享 readiness 失败时，C2 HTTP 无法建立受信证据也返回前一错误，可用 `/readyz` 区分宿主未就绪。非活动配置或依赖变化常见 409，查询阶段的依赖断开为 503。调用方逐项核对实际配置与预期键/摘要、Scope 与本次受信请求，并保存调用 ID 以便 D3/G2 对账。当前 `generated.sparql_digest` 值是配置摘要，实际执行语句的摘要需独立权威提供。 [实际 C2 HTTP 映射](../../modules/ontologymodel/backend/src/cognitive_platform/c2_http.py#L25) [实际 QueryResult](../../modules/ontologymodel/backend/src/cognitive_platform/domains/c_resources/c2_model.py#L174)

## 离线复验入口

在 `modules/ontologymodel` 下使用现有 Python 依赖，设置 `PYTHONPATH=backend/src`，运行以下套件。内含标准工厂、受信 TestClient、同一实例 inproc 和合成数据。实际 MySQL/Ontop 联验须等独立授权，不用夹具替代签收。

```powershell
$env:PYTHONPATH = (Resolve-Path .\backend\src).Path
python -m pytest -q -p no:cacheprovider backend/tests/unit/test_weknora_preprod_host.py backend/tests/unit/test_preprod_c2.py backend/tests/unit/test_trusted_host.py backend/tests/contract/test_int02_abc_provider.py backend/tests/contract/test_a4_consumer_bundle.py
```

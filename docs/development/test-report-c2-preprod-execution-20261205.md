# A/B/C 到 D/E 的真实 C2 预生产执行测试报告（2026-12-05）

## 结论

本轮在隔离预生产环境提供了一条可执行的
`RELATIONAL_SEMANTIC_QUERY` 资产，并完成 A/B/C C2 → Ontop →
MySQL → D/E 执行结果与证据回读链路。

该结果证明指定资产、映射、`ACTIVE` ConfigRef、受控查询、持久执行结果和证据
读回在真实组件上贯通。它不是正式 IdP、HTTPS、双租户撤权或生产 F/G 切换的
验收结论。

## 真实组件与固定输入

| 项目 | 本次实测值 |
|---|---|
| A/B/C 元数据库 | `abc_issue_fix_meta` |
| 业务事实库 | `Ontology_Demo_Database` |
| 资产 | `62c8b0ca15f840aca61cc627fd7fc2f6` |
| 映射 | `abc-val-chain@1.1.0` |
| C2 ConfigRef revision | `1` |
| ConfigRef digest | `0e3703e1cf61417da4aeefeb19db42ed08f27896ea2d8effad245116e4b21a7e` |
| 依赖修订 | `f2355cf96217525579178193844196b326e43792dc2b07c19b964507c677df36` |
| Ontop | `5.5.0`，仅监听 `127.0.0.1:18730/sparql` |
| 数据库身份 | C2 专用写入账号；Ontop 独立只读账号 |
| 查询 | `customer-order` 的受控 `COUNT`，固定期望值 `4` |

部署清单位于 `/opt/cognara/abc-c2-runtime/manifest.json`，审计流水位于
`/opt/cognara/abc-c2-runtime/audit.jsonl`。清单和本报告均不包含口令、JWT
或 delegation。

## 云端执行与证据

D/E 预生产实例使用
`DE_C2_MODE=http`、`DE_C2_URL=http://127.0.0.1:18082` 和
`DE_FG_DOWNSTREAM=integrated`。真实执行回执：

```text
execution_id: exe_793ce5ee3a944aa392ea31b0c0b28d88
status: SUCCESS
rows: [{"count":"4"}]
row_count: 1
duration_ms: 524
result_digest: sha256:15dd3bcb2f9d5197f633d862f2b03bf956365198208aedb616671ba0f9e7e5d0
```

证据读回：

```text
evidence_id: evd_1c368797cb7d44508d17c03f4c744a68
GET /internal/v1/executions/exe_793ce5ee3a944aa392ea31b0c0b28d88/evidence
HTTP 200
```

C2 激活审计回执：

```text
preprod-audit.b12c25f47d0001b48604b213fc178fcdee467c76d475a1d4f6394f473135cb1f
```

## 本地专项验证

| 范围 | 命令 | 实际结果 |
|---|---|---|
| 可信宿主、临时身份源、C2 清单与 scope | `python -m pytest tests/unit/test_preprod_c2.py tests/unit/test_trusted_host.py tests/unit/test_weknora_preprod_host.py -q` | `30 passed` |
| A/B/C INT-02、OPT-03、OPT-04、可信宿主 | `python -m pytest tests/contract/test_int02_abc_provider.py tests/contract/test_opt03_trusted_a4_fixture.py tests/contract/test_opt04_a4_provider.py tests/unit/test_trusted_host.py tests/unit/test_weknora_preprod_host.py -q` | `114 passed` |
| D/E C2/G1 HTTP 适配器真实 TCP | `python -m pytest tests/test_fg_http_adapters_tcp.py -q` | `18 passed` |
| F/G 直接执行契约 | `python -m pytest tests/test_fg_direct_execution_contract.py -q` | `17 passed` |
| 正式契约兼容冻结 | `python scripts/validate-fg-contract-freeze.py` | `18 paths, 21 operations, 16 D/E routes, 1 open item` |
| A/B/C Seed SQL | `python scripts/validate-abc-seed-sql.py` | 9 个必需表，语法通过 |
| R02/R18 文档同步 | `python scripts/validate-r02-r18-doc-sync.py` | 17 个设计条目、66 个 R18 位置通过 |

Windows 本机全量 discovery 曾出现共享临时目录状态污染；上述对应专项均使用独立
`--basetemp` 复跑通过。完整 Linux CI 仍是合并门禁，Windows 运行不能替代。

## 双租户、撤权、故障与证据回读

隔离 stage 使用三个预置租户完成同一请求矩阵：

| 场景 | 实际结果 |
|---|---|
| tenant 1 可见资产，tenant 2 不可见，tenant 3 可见 | A4 目录均 HTTP 200；可见资产数分别为 1、0、1 |
| tenant 3 `EXECUTION_CONTEXT` | HTTP 200，`execution.status=COMPATIBLE` |
| tenant 3 真实执行 | HTTP 200，`SUCCESS`，返回唯一 COUNT 行，执行 `exe_a47d7b4719bf49f6a7ef6fd57c412856` |
| tenant 2 使用同一资产/ConfigRef 执行 | HTTP 403，未进入 C2 |
| tenant 2 读取 tenant 3 证据 | HTTP 403 |
| tenant 3 直接 Bearer 撤权 | 下一次 A4 请求以 HTTP 503 失败关闭，未继续返回目录 |
| Ontop 停止后执行 | HTTP 503，错误码 `CAPABILITY_UNAVAILABLE` |
| Ontop 恢复后 A4 readiness | `/readyz` 恢复 200，故障请求未伪造成成功 |

故障恢复轮的真实成功执行是
`exe_a22af671c9454bb68f10299a0292c56e`；正常执行和故障后恢复均为 1 行、值为
`4`。证据读取接口在成功执行后返回 HTTP 200；执行 ID 本身仍作为证据关联键。
跨租户证据读取返回 403。

复跑入口为
`python deployment/preprod/accept_c2_execution.py --exercise-fault`。脚本临时写入
的 `codex-c2-*` access token 在 `finally` 中删除，实测残留数为 0。

Ontop 5.5.0 没有 bind-address 参数，会监听通配地址。部署增加幂等 IPv4/IPv6
宿主防火墙规则拒绝非回环的 18730 流量，并在 Ontop systemd 启动前执行；实测
回环 `ASK` 返回 200，公网访问不可达。

## 受影响接口与兼容方式

- A/B/C 新增回环 C2 查询口
  `POST /c2/v1/semantic-query`，只接收经 F/G delegation 证明的受控
  `QueryRequest`，不接收调用方自带的 SQL、SPARQL、scope 或版本。
- A4 `EXECUTION_CONTEXT` 继续使用既有 `READY` 语义；预生产 C2 资产由 A4
  投影为可执行，并由 D/E 每次重新观察依赖。
- D/E 既有内部执行与证据接口不变，仅增加 `RELATIONAL_SEMANTIC_QUERY` 的
  HTTP C2 分派；`bridge` 仍是默认生产路径。
- F/G 正式请求和 `ToolExecutionArguments` 增加关系查询载荷；未实现的
  `GRAPH_QUERY` 与 `DOCUMENT_RETRIEVAL` 继续拒绝。
- 兼容缺口 `FGX-06` 保持 `OPEN`，不把当前直接执行兼容 Profile 冒充正式冻结。

## 未完成与生产阻塞

- 当前身份仍为 `TRUSTED_HOST_IDENTITY_MODE=weknora-local`，缺正式
  issuer、audience、JWKS、真实用户/Application/Agent 映射和撤权接口。
- 尚无正式域名与证书，未配置公网 HTTPS。
- 双租户、撤权和故障矩阵需要在预生产继续验收。
- 生产 F/G 仍在 `cognara-weknora.service` / `127.0.0.1:18080` 使用
  bridge；本轮没有切换生产，也没有删除回滚路径。

# 联调宿主搭建记录（#240 / #391）

> 目的：把"跑一次真实 A4 + C2 联调"所需的环境步骤固化下来，避免每次都重新摸索。
> 记录时间：2026-12-05；环境：WSL Ubuntu 24.04 + `/opt/abc/venv` + 测试库 `Ontology_Demo_Database`。

## 1. 前置

| 组件 | 版本/位置 | 说明 |
|---|---|---|
| A/B/C 代码 | `modules/ontologymodel` | 不修改，只读使用 |
| A/B/C venv | `/opt/abc/venv` | 已装 fastapi/httpx/pytest/jsonschema |
| MySQL | WSL 8.0.46，库 `Ontology_Demo_Database` | 账号 `cognara` |
| Java | OpenJDK 17 | `apt-get install -y openjdk-17-jre-headless` |
| Ontop | 5.5.0，`/opt/ontop` | `ontop-cli-5.5.0.zip` 解压 |
| JDBC | `/opt/jdbc/mysql-connector-j-8.4.0.jar` | Maven Central |

## 2. 只读账号

```sql
CREATE USER IF NOT EXISTS 'ABC_ONTOP_READONLY'@'127.0.0.1' IDENTIFIED BY '<password>';
GRANT SELECT ON Ontology_Demo_Database.* TO 'ABC_ONTOP_READONLY'@'127.0.0.1';
```

## 3. A1 种子（资产）

```bash
cd modules/ontologymodel
python -m scripts.seeds.a1_minimum --check  --approval-evidence-ref test-approval-2026-12-05
python -m scripts.seeds.a1_minimum --apply  --confirm-database Ontology_Demo_Database \
       --approval-evidence-ref test-approval-2026-12-05
```

产出：`asset_id=ee2895d1e2b74bf4920d5dcb83389992`，A6=EFFECTIVE。

## 4. C2 配置 + Ontop

```bash
export ONTOP_USER=ABC_ONTOP_READONLY ONTOP_PASSWORD=<password>
export PREPROD_USER_ID=test-operator PREPROD_APPLICATION_ID=abc-val-test PREPROD_TENANT_ID=3

# 生成 OBDA/TTL（离线可做）
python -m scripts.seeds.c2_minimum prepare --bundle-dir /tmp/c2bundle --state-file /tmp/c2state.json

# 启动 SPARQL 端点
nohup bash /opt/ontop endpoint \
  -m /tmp/c2bundle/mapping.obda -t /tmp/c2bundle/ontology.ttl \
  -p /tmp/c2bundle/ontop.properties --port 18730 --disable-portal-page \
  > /tmp/ontop.log 2>&1 &

# 自检
curl -s "http://127.0.0.1:18730/sparql?query=ASK%7B%7D"   # 200
```

当前库状态：`c2_runtime_config` rev2 = **ACTIVE**，`c2_runtime_slot.current_revision=2`。

> `c2_minimum activate` 在本环境会报 `CONFIG_NOT_CANDIDATE`，但配置已 ACTIVE；
> 重跑前先查 `c2_runtime_config.runtime_status`，不要盲目重建。

## 5. 测试宿主

`联调harness/abc_host.py`：

```bash
export PYTHONPATH="$M/backend/src" ABC_DB_PASSWORD=<pwd>
/opt/abc/venv/bin/python abc_host.py    # 监听 8001
```

关键点（踩过的坑）：

1. **A4 discover 空**：`reviewer_verifier.verify()` 必须返回
   `ReviewerAuthorization(decision=ALLOW, evidence_ref=<与 A6 review_ref 一致>)`。
   `evidence_ref` 不一致会被静默跳过。
2. **A4 EXECUTION_CONTEXT 仍 NOT_READY**：宿主没提供 `ExecutionReferences` 端口。
   参考实现：`be08_a4.py::ExecutionEvidenceReferences`、`preprod_c2.py::_ExecutionReferencePort`。
   它依赖 `C2CountQueries.describe_context_snapshot()`，而后者需要真实
   `structure_reader` / `resource_readiness`（空实现会报 `DEPENDENCY_UNAVAILABLE`）。

## 6. D/E 侧验证命令

```bash
# 诊断模式
curl -s http://127.0.0.1:8033/health/diagnostics | jq .

# abc 模式（D/E 从 A4 取资产）
export DE_A4_MODE=abc DE_A4_URL=http://127.0.0.1:8001 DE_ABC_SERVICE_TOKEN=test-token
# D1 会在 A4 返回 NOT_READY 时 fail-closed：ASSET_UNAVAILABLE
```

## 7. 已知缺口（截至 2026-12-05）

| 缺口 | 影响 | 归属 |
|---|---|---|
| 宿主缺 `ExecutionReferences` | A4 永远 NOT_READY | 宿主装配（等 A/B/C 给端口清单/preprod 宿主） |
| 远端 8033 是旧构建 | 无 inproc C2 / 诊断端点 / 负荷承诺 | 部署窗口 |
| 成本主数据缺失 | 加班/替代/延期金额算不出 | #373 |

## 8. 2026-12-05 尝试补齐 ExecutionReferences（未成功，记录踩点）

目标：让 A4 `EXECUTION_CONTEXT` 从 `NOT_READY` 变 `COMPATIBLE`。

做法（测试宿主 `ABC_EXEC_REFS=1`）：

1. 复用 `scripts.seeds.c2_minimum` 的真实装配（`SeedSecurity`、`StructureProofs`、`build_services`）拿到带 ACTIVE 配置的 `C2Service`
2. `C2CountQueries` + `ExecutionEvidenceReferences` 作为 `execution_references`
3. `ExactCompatibility` + 自建 registry（用 `describe_context_snapshot` 判等）作为 `version_compatibility`
4. `Deployments(endpoint, binding)` 并 `bind(config, connection)` 解决 `ONTOP_BINDING_UNAVAILABLE`

结果：仍 `UNAVAILABLE` / `NOT_READY`。已确认的两个拦路点：

- A4 会用**宿主自己的 evidence**（`{"test-host": True}`）去调 C2 状态；`c2_minimum` 的 `SeedSecurity` 只认自己的 evidence，
  需要加"状态提供者"包装把 evidence 换成种子身份（已加，仍不够）
- A4 对 `asset_id` 入口做 `asset_key` 校验后还有候选集/访问校验，测试宿主与种子宿主的身份/策略混用会触发 `AuthorizationDenied`

结论：**不建议继续在测试宿主上拼装**，容易变成"自造宿主"。
正解是 A/B/C 提供最小端口清单或直接给参考宿主（preprod 宿主），我们照抄装配。

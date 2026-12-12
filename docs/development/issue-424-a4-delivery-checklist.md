## #424 A4 投影维护交付清单

- **交付位置** · 团队仓 `main`，修复提交 [1c12a21](https://github.com/Jacksonhuf/enterprise_ai/commit/1c12a217839189b8dabcc8f815737e20e060c7ca)
- **验收资产** · `62c8b0ca15f840aca61cc627fd7fc2f6`（`ABC-VAL supply chain`，`abc-val/supply-chain`）
- **状态** · A4 投影维护已完成本地回归。预生产首轮验收（2026-12-12 下午）**未通过**（见 [failure](./issue-424-preprod-acceptance-failure-2026-12-12.md)）；同日晚间完成受管环境修复后**复验通过**（见 [remediation](./issue-424-preprod-remediation-2026-12-12.md)）。

### 本次交付

- [abc_provider.py](https://github.com/Jacksonhuf/enterprise_ai/blob/1c12a217839189b8dabcc8f815737e20e060c7ca/modules/ontologymodel/backend/src/cognitive_platform/abc_provider.py) 接入 A2 元数据更新和 A6 生效、停用提交后的刷新回调，提供宿主内部重建入口。
- [weknora_preprod_host.py](https://github.com/Jacksonhuf/enterprise_ai/blob/1c12a217839189b8dabcc8f815737e20e060c7ca/modules/ontologymodel/backend/src/cognitive_platform/weknora_preprod_host.py) 通过专用数据库账户维护投影。宿主在进程内签发按资产限定的维护证据，增强搜索可触发缺失或过期投影的补建。
- [test_a1_minimum_seed.py](https://github.com/Jacksonhuf/enterprise_ai/blob/1c12a217839189b8dabcc8f815737e20e060c7ca/modules/ontologymodel/backend/tests/unit/test_a1_minimum_seed.py) 覆盖同一资产空投影读取、搜索补建、重复重建和 A2/A6 提交后刷新。
- [test_weknora_preprod_host.py](https://github.com/Jacksonhuf/enterprise_ai/blob/1c12a217839189b8dabcc8f815737e20e060c7ca/modules/ontologymodel/backend/tests/unit/test_weknora_preprod_host.py) 覆盖维护证据隔离、资产范围和专用数据库连接。
- [trusted_host.md](https://github.com/Jacksonhuf/enterprise_ai/blob/1c12a217839189b8dabcc8f815737e20e060c7ca/modules/ontologymodel/docs/development/trusted_host.md#a4-projection-maintenance) 记录宿主配置和重建命令。

### 本地证据

- 使用上述资产 ID 和仓库中的供应链模型。在投影为空的情况下，A4 目录、单资产上下文和 Context Bundle 均返回 `200`，并返回同一资产。增强搜索会生成投影。
- 从空投影重建返回 `REFRESHED`，重新装配服务后重复重建返回 `UNCHANGED`。元数据更新、停用和重新生效均能刷新或失效投影。
- 保留 Git 原始文件字节的临时目录中，A/B/C 单元及契约测试 **752 项通过**。提交前，A4、受信宿主和相关契约定向复测 **171 项通过**。以上使用本地测试夹具。真实 MySQL 持久化、F/G 端到端和预生产重启验收待执行。
- 源码核对确认，在 `FG_CATALOG_MODE=abc` 模式下，F 的资产目录和上下文走 A4。请求中使用的 A1 资产 ID 是授权范围和资产引用。 [F/G 选择器实现](https://github.com/Jacksonhuf/enterprise_ai/blob/1c12a217839189b8dabcc8f815737e20e060c7ca/backend/platform/internal/platform/api/a4_selector.go)

### 预生产配置与重建

- [x] 从团队仓 `main` 部署包含 `1c12a21` 的 A/B/C 版本。确认 `TRUSTED_HOST_ENV=preprod`，实际 adapter 为 `cognitive_platform.weknora_preprod_host:build_bindings`，且目标元数据库已有 `a4_search_projection` 表。确认 F/G 使用 `FG_CATALOG_MODE=abc`（并配置 `ABC_BASE_URL=http://127.0.0.1:18082`）。
- [x] 通过受管环境同时配置 `ABC_A4_PROJECTION_USER` 和 `ABC_A4_PROJECTION_PASSWORD`。该账户仅需对目标元数据库的 `a4_search_projection` 表有 `SELECT`、`INSERT`、`UPDATE` 权限。
- [x] 在 `ABC_PREPROD_POLICY_FILE` 的 `principals` 中添加内部维护条目 `a4-projection-maintenance`。条目的 `assets` 包含验收资产 ID，`models` 包含对应的 `domain`、`model`、`version`。版本以现场 A6 当前生效记录为准。另行核对验收管理员的目录和逐资产授权。
- [x] 在 `modules/ontologymodel` 下，使用部署的 Python 和与 A/B/C trusted host 相同的受管环境，连续执行两次下方命令。已有一致投影时，两次均可返回 `UNCHANGED`。

```bash
PYTHONPATH=backend/src python -B -m scripts.poc.be12.rebuild \
  cognitive_platform.weknora_preprod_host:projection_maintenance_from_env \
  62c8b0ca15f840aca61cc627fd7fc2f6
```

实测：首次 `REFRESHED`，立即重复与重启后重复均为 `UNCHANGED`。

### 同资产验收与回传

- [x] 用轮换后的预生产管理员账号登录。可通过 `GET /api/v1/cognitive/me` 核对会话中的 `tenant_id`、`actor_user_id` 和角色。
- [x] 在 F/G 资产页面确认下列请求返回 `200`，目录能找到目标资产，上下文也对应同一个资产 ID。

```text
GET /api/v1/cognitive/selectors/assets?query=
GET /api/v1/cognitive/selectors/assets/62c8b0ca15f840aca61cc627fd7fc2f6/context?level=STANDARD
```

- [x] 记录重建结果和目标资产的投影行数。按预生产流程重启 A/B/C trusted host 后复测同一资产的目录和上下文，并核对行数和重建结果。
- [x] 如仍返回 `404`，请回传失败接口、时间、请求编号、脱敏的 `tenant_id`、`actor_user_id`、`application_id`（如有），以及目录授权和该资产逐项授权的命中结果。如可定位，补充首个被拒绝的 `action/scope`。凭据、Cookie、Token 和原始委托留在受管环境。

复验细节与配置清单见 [issue-424-preprod-remediation-2026-12-12.md](./issue-424-preprod-remediation-2026-12-12.md)。

### 原因归属与防复发

- **已确认的 A/B/C 缺口**是 trusted host 缺投影维护证据和 A2/A6 刷新接线，代码侧已在 `1c12a21` 补齐。
- **预生产首轮失败**叠加配置缺口：缺 `weknora.db` → `/readyz` 503；缺投影账户与 `a4-projection-maintenance`；`seed-approval.json` 过期阻断 rebuild；F/G 未设 `ABC_BASE_URL`；AuthKit 管理员主体未入 policy。健康窗口内的 Discover 404 **未证实**由空投影引起（Discover 不读投影），优先按委托主体与 policy 授权比对；空投影是独立维护缺口。
- **发布验收**保留真实 AuthKit 会话的同资产检查，覆盖有权目录、上下文、越权拒绝和空投影读取。F/G 与 A4 用同一个请求关联编号，在受限日志中记录脱敏的授权阶段、决策与原因，便于在保留对外 `404` 语义的同时定位拒绝。
- **运维**：审批证据有 TTL，到期前需轮换；`weknora-local` 仍依赖 `weknora.db` 文件存在。
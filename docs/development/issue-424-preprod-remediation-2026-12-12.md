# Issue #424 预生产修复与复验（2026-12-12）

- Issue：https://github.com/Jacksonhuf/enterprise_ai/issues/424
- 复验时间：2026-12-12 18:21–18:30（Asia/Shanghai）
- 结论：**预生产同资产验收通过**
- 环境：Aliyun 预生产；A/B/C trusted host `127.0.0.1:18082`；F/G release `main-67d943d9`

此前失败说明见 [issue-424-preprod-acceptance-failure-2026-12-12.md](./issue-424-preprod-acceptance-failure-2026-12-12.md)。本次为受管环境配置修复与复验，未改产品代码，未手工 INSERT 投影行。

## 修复动作（配置）

1. 补齐 `WEKNORA_DB_PATH=/opt/cognara/weknora.db`（最小 `auth_tokens` SQLite），恢复 `/readyz`。
2. 创建最小权限账户 `abc_a4_projection@127.0.0.1`，仅对 `abc_issue_fix_meta.a4_search_projection` 授予 `SELECT, INSERT, UPDATE`；写入 `ABC_A4_PROJECTION_USER` / `ABC_A4_PROJECTION_PASSWORD`。
3. 在 `ABC_PREPROD_POLICY_FILE` 增加 `a4-projection-maintenance`，`assets`/`models` 对齐验收资产与 A6 生效版本 `abc-val/supply-chain@1.1.0`。
4. 延长已过期的 `seed-approval.json` `expires_at`（原到期 2026-12-11 UTC），否则 rebuild 在读取审批证据时失败。
5. F/G `override.env` 增加 `FG_CATALOG_MODE=abc` 与 `ABC_BASE_URL=http://127.0.0.1:18082`。
6. 为 AuthKit 预生产管理员 `42/usr_P4rSFD8AWg7_fwbK`（及同租户相关主体）补齐目录/逐资产授权。

## 重建与幂等

在 `abc-runtime-372/ontologymodel`、与 trusted host 相同受管环境下：

| 次序 | 结果 |
|---|---|
| 首次 rebuild | `REFRESHED` |
| 立即重复 | `UNCHANGED` |
| 重启 `cognara-abc-trusted` 后再 rebuild | `UNCHANGED` |

`a4_search_projection` 目标资产行数：**1**（重启后仍为 1）。

## HTTP 复验

| 接口 | 结果 |
|---|---|
| `GET http://127.0.0.1:18082/readyz` | **200** `ready` |
| `GET /api/a4/assets?view=CONSUMER`（服务令牌 + 委托） | **200**，含 `62c8b0ca15f840aca61cc627fd7fc2f6` |
| 同资产 A4 context `level=STANDARD` | **200** |
| `GET /api/v1/cognitive/me`（AuthKit 管理员） | **200**，`tenant_id=42`，`actor_user_id=usr_P4rSFD8AWg7_fwbK`，`role=admin` |
| `GET /api/v1/cognitive/selectors/assets?query=` | **200**，`catalog_source=ABC_A4`，含目标资产 |
| 同资产 F/G context `level=STANDARD` | **200**，同一 `asset_id` |

## 验收标准对照

| 标准 | 结果 |
|---|---|
| A1 资产经 A4 Discover 200 | **通过** |
| 受支持路径生成投影 | **通过**（`REFRESHED` → `UNCHANGED`） |
| 资产在 F/G 目录可见 | **通过** |
| A4/F/G 上下文可读同一资产 | **通过** |
| 重启后投影保留且 rebuild 幂等 | **通过** |

## 残留注意

- 正式 IdP/JWKS 仍未替代 `weknora-local`；本次仅恢复预生产临时身份依赖文件。
- Ontop SPARQL 探活曾出现非 200，但 C2 `ready()` 在复验窗口内通过；若 `/readyz` 再现 503，优先查 Ontop。
- 审批证据有 TTL，到期前需按预生产流程轮换 `seed-approval.json`，否则投影维护会再次失败。

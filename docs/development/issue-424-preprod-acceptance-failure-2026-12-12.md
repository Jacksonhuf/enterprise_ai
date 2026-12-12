# Issue #424 预生产验收失败说明（2026-12-12）

- Issue：https://github.com/Jacksonhuf/enterprise_ai/issues/424
- 验收时间：2026-12-12 16:23（Asia/Shanghai）
- 结论：**未通过**
- 环境：预生产 Aliyun；A/B/C trusted host `127.0.0.1:18082`；验收时 F/G release `main-67d943d9`

本次验收未手工改库、未插入投影行。

## 验收标准对照

| 标准 | 结果 | 说明 |
|---|---|---|
| A1 现有资产经 `GET /api/a4/assets?view=CONSUMER` 返回 200 | **失败** | 验收当场为 **503 `UNAVAILABLE`**；宿主健康窗口内曾长期为 **404** |
| `a4_search_projection` 可由受支持维护路径生成 | **失败** | 表行数 **0**；未配置投影维护账户；policy 无 `a4-projection-maintenance` |
| 资产 `62c8b0ca15f840aca61cc627fd7fc2f6` 在预生产浏览器目录可见 | **失败** | Discover 未 200，无法在 F/G 资产目录完成可见性验收 |
| A4 上下文可读同一资产 | **失败** | context → **503** |
| 重启后投影不丢 / 可幂等重建 | **未完成** | 无投影行且宿主不可用，未执行 rebuild |
| 回归测试覆盖「A1/A6 有效、projection 为空」 | **代码侧通过** | 团队仓 `main` 含 `1c12a21` 及相关单测 |
| 提供预生产 HTTP / DB / 复验证据 | **已取证** | 见下文 |

## 失败根因分层

验收失败不是单一瞬时故障，而是两层问题叠加。

### A. 观测到的 Discover 404（根因未证实）

在 A/B/C trusted host `readyz=200` 的健康窗口内，Discover 对已登记资产持续返回 404：

- journal（机器本地 CST）：`2026-12-11 09:22` 起至 `2026-12-12 07:47` 多次  
  `GET /api/a4/assets?limit=20&view=CONSUMER` → **404 Not Found**
- 与 Issue 描述一致：F/G 已能带服务令牌与 delegation 调到 A/B/C，失败发生在 A4 内部。

数据库事实（验收时）：

- `a1_asset`：**1**（目标资产 `62c8b0ca15f840aca61cc627fd7fc2f6` / `supply-chain` 存在）
- `a4_search_projection`：**0**

**不得把空投影直接写成该 Discover 404 的根因。** `A4Service.discover` 读取 A1/A6，不依赖 `a4_search_projection`；本地回归也覆盖「投影为空时 Discover 仍 200」。因此当日 404 的真实原因在验收窗口内**未证实**，应继续按身份/委托主体与 policy 授权比对排查，而不是仅用 rebuild 投影解释。空投影仍是独立缺口（影响增强搜索与部分上下文路径），需走受支持维护配置补齐，但不能替代 404 归因。
### B. 预生产配置/运行层（阻塞完成剩余验收）

验收当场（约 16:21–16:23 Asia/Shanghai）宿主已不可用：

- `GET /readyz` → **503** `{"status":"unavailable"}`
- `GET /api/a4/assets?view=CONSUMER` → **503** `{"error":{"code":"UNAVAILABLE"}}`
- 同资产 context → **503**

配置缺口（仅列变量名 / 结构，不含秘密）：

1. **投影维护未落地**
   - `ABC_A4_PROJECTION_USER` / `ABC_A4_PROJECTION_PASSWORD`：在 `abc-trusted-host.env`、`weknora.env`、`cognara.env`、`ontologymodel.env` 中均为 MISSING
   - `ABC_PREPROD_POLICY_FILE` principals：无 `a4-projection-maintenance`
2. **身份依赖异常（导致 503）**
   - `TRUSTED_HOST_IDENTITY_MODE=weknora-local`
   - `WEKNORA_DB_PATH=/opt/cognara/weknora.db` 文件缺失
   - JWKS URL 为空 / 不可用 → 与 readyz 503 一致
3. **代码部署状态**
   - 运行树 `/opt/cognara/abc-runtime-372` 已含 projection maintenance 相关实现
   - 检出目录 `/opt/cognara/enterprise_ai` 当时 HEAD=`a8709b26`，不是 `1c12a21` 的祖先
   - 即便 runtime 含代码，缺少投影账户 + policy 仍无法走受支持 rebuild

## 与交付说明的对照

本地/代码侧已说明 A2/A6 可刷新投影、增强搜索可补建，并用资产 `62c8b0…` 在本地验证过空投影恢复。

| 交付要求 | 预生产现状（验收时） |
|---|---|
| 配置 `ABC_A4_PROJECTION_USER/PASSWORD` | 未配置 |
| policy 含 `a4-projection-maintenance` | 未配置 |
| 管理员登录后目录+上下文均 200 | 因 404/503 未完成 |

**代码修复存在，预生产联调配置与身份依赖未就绪 → 业务验收不能判通过。**

## 复验前建议（环境变更需授权）

1. 恢复 A/B/C 身份可用性：补齐 `weknora.db`，或切换到可用 AuthKit/JWKS，使 `/readyz` 回到 200。
2. 按 `docs/development/issue-424-a4-delivery-checklist.md` 配置投影维护账户与 policy，走受支持 rebuild（禁止手工 INSERT 投影行）。
3. 确认 `a4_search_projection` 出现目标资产行后，再验 Discover/Context 200 与浏览器目录可见。
4. 重启 trusted host 后复验投影仍在或 rebuild 幂等。
5. 若仍 404：回传失败接口、request id、脱敏授权检查，勿附密码或 Token。

## 状态

本次验收（当日下午取证窗口）：**不通过**。

**后续**：同日晚间已在受管环境完成配置修复与复验，结论改为通过。见 [issue-424-preprod-remediation-2026-12-12.md](./issue-424-preprod-remediation-2026-12-12.md)。本文档保留为失败取证记录，不作覆盖。

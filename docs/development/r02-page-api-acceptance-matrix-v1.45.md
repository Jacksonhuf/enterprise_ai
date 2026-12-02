# R02：页面 / API 验收矩阵（v1.45 夹具，矩阵修订 v1.51）

> 口径：17个F/G设计条目逐条挂路由、源码、R18抽页、主要API与缺口；不表示R02/R18
> 已关闭。另登记3个B1本体工作台A/B对接补充映射。机器源为
> `fixtures/r02-page-api-acceptance-matrix-v1.45.json`，当前R18 manifest为66个抽页。

## 当前状态

| 指标 | 当前值 | 说明 |
|---|---:|---|
| 设计条目 | 17/17 | 已登记路由、视图和R18抽页 |
| 主要API登记 | 31个唯一API | 逐项匹配 Go `server.go` 注册路由 |
| R18抽页 | 66/66 | 与 `frontend/r18-baselines/manifest.json`一致 |
| 本地Chromium/pixel基线 | 66/66 | 仅本地/Mock；不代表真实A/B组件或生产 |
| 真实身份/A–E | 0/17 | R09–R12阻塞 |
| Figma逐字段核对 | 17/17 matched | 见field checklist v1.55 |
| Figma最终人工签收 | 0/17 | 全局阻塞 |
| 生产UAT | 0/17 | R22未执行 |

缺口码：`FIGMA_SIGNOFF`、`FIELD_BY_FIELD`、`REAL_IDENTITY`、`REAL_MODEL_AE`、
`KEYBOARD_A11Y`、`TAB_PIXEL_GAP`、`ONLINE_ROLLBACK_OUT_OF_SCOPE`、
`CROSS_SERVICE_DELIVERY`、`REAL_SUBJECT_SCOPE`、`REAL_SAMPLING`、`NOT_BILLING`、
`NO_FULL_USER_BROADCAST`。

## 17项矩阵

| ID | 路由 | 视图 | R18抽页 | 联调 | 仍开放 |
|---|---|---|---|---|---|
| PAGE-001 | `/apps` | Applications.vue | apps-narrow, chat-user, session-sidebar及窄屏 | Demo | 真实模型/A–E、Figma签收 |
| PAGE-002 | `/apps/:id/chat/:sessionId` | Chat.vue | chat-user及窄屏 | Demo/Mock | 真实模型、远端取消、Figma |
| PAGE-F2-01 | `/build/apps` | Applications.vue | build-apps-engineer及窄屏 | Demo | Figma签收 |
| PAGE-F2-02 | `/build/apps/:id/edit` | Editor.vue | editor / publish-review及窄屏 | Demo | 真实引用、最终键盘/Figma |
| CAND-05 | `/build/apps` | Applications.vue | build-apps-engineer及窄屏 | Demo | 字段签收 |
| CAND-06 | `/build/apps/:id` | ApplicationDetail.vue | app-detail-build及窄屏 | Demo | 默认撤回策略、Figma |
| CAND-07 | `?tab=releases` | ApplicationDetail.vue | build-releases及窄屏 | Demo | 线上回滚不在本期 |
| CAND-08 | `?tab=users` | Governance.vue | governance-access-users及窄屏、forbidden | Demo | 真实身份 |
| CAND-09 | `?tab=groups` | Governance.vue | governance-access-groups | Demo | 真实身份 |
| CAND-10 | `?tab=clients` | Governance.vue | governance-access-clients及窄屏 | Demo | 真实身份、Figma |
| CAND-11 | `?tab=roles` | Governance.vue | governance-access-roles | Demo | 真实身份 |
| CAND-12 | `?tab=grants` | Governance.vue | governance-access, grants窄屏 | Mock CAS | 真实主体范围 |
| CAND-13 | `/governance/audit` | Governance.vue | governance-audit及窄屏 | Mock | 跨服务投递 |
| CAND-14 | `?tab=services` | Governance.vue | services-engineer及窄屏 | Mock | 真实采样、Figma |
| CAND-15 | `?tab=exceptions` | Governance.vue | gov-ops-exceptions及窄屏 | Mock | Figma |
| CAND-16 | `?tab=usage` | Governance.vue | gov-usage及窄屏 | Mock | 非账单口径 |
| CAND-17 | `/settings/:section` | Settings/Governance | ops-settings及窄屏 | Mock | 全员公告 |

## 挂靠项

- `SETTINGS-SECTIONS`：`settings-models`、`settings-profile`、`settings-general`、
  `settings-tenant`、`assets-engineer` 及窄屏；
- 公共登录/拒绝态：`login-public`、`forbidden-user` 及窄屏；
- 运维Drawer审计：`governance-ops-audit`及窄屏；
- 服务目录：`services-engineer`与`services-narrow`均已存在；
- **B1-WORKBENCH-DIRECTORY**：`ontology-directory`与`ontology-directory-narrow`，
  F/G只经Go BFF访问B1授权发现和版本目录；
- **B1-WORKBENCH-IMPORT**：`ontology-import`与`ontology-import-narrow`，
  页面不越过Go BFF直连A/B；
- **B1-WORKBENCH-VERSION**：`ontology-version-structure|topology|validation|graph|comparison|references`
  及各自窄屏；覆盖六页签、对象roving focus、加载/拒绝/重试和成功Mock数据。

上述B1条目是前端集成矩阵，不增加原有17个F/G产品设计条目，也不把页面级Mock记为
真实A/B组件验收。真实B1接口、身份权限和生产证据仍归R09–R12/R22。

## 权限边界

F/G只负责选择、配置、展示和验收API兼容。A–E知识库、图谱、Mapping、专业资产页面归属
未确认前只保留导航/引用，不建设平行系统。真实身份、商业模型、A/B/C、MySQL、多实例、
SLO与联合UAT仍按R09–R22独立验收。

关联：[R18缺口清单v1.45](r18-gap-checklist-v1.45.md) ·
[R02机器矩阵](fixtures/r02-page-api-acceptance-matrix-v1.45.json) ·
[R18 manifest](../../frontend/r18-baselines/manifest.json)

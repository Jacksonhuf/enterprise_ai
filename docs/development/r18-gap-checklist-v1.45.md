# R18缺口清单（当前v1.45）

> 当前抽页源：`frontend/r18-baselines/manifest.json`。矩阵v1.51新增16个B1本体
> 工作台抽页，总计66个，均使用本地Chromium spot/pixel基线；新增页使用页面级Mock
> API，不等于真实A/B组件、Figma最终人工签收或生产UAT。

## 汇总

| 维度 | 当前 | 仍缺 |
|---|---:|---|
| Chromium烟测 | 66/66 | 真实环境复测 |
| PNG/manifest/pixel门禁 | 66/66 | 最终视觉差异签收 |
| Figma绑定节点 | 3 | 其余页面node-id/人工签收 |
| Figma字段核对 | 17/17 matched | 产品/设计最终签字 |
| 空/错/加载契约 | 9页面+App壳 | 逐页截图矩阵 |
| 键盘/Dialog/Drawer静态契约 | 已接入 | 实际键盘矩阵/读屏 |
| 真实身份导航 | Demo | SSO后复测 |
| R18整项 | 未关闭 | R02字段签字+联合UAT |

## 66个抽页

### 登录与应用

| slug | 路径/状态 | 仍开放 |
|---|---|---|
| `login-public` / `login-public-narrow` | `/login`宽/窄 | Figma、真实SSO |
| `apps-user` | `/apps`宽 | 真实模型/身份 |
| `apps-narrow` | `/apps`窄 | 真实模型/身份 |
| `chat-user` / `chat-user-narrow` | 应用入口聊天 | 真实模型、远端取消 |
| `session-sidebar` / `session-sidebar-narrow` | 会话侧栏 | Figma、真实历史 |
| `forbidden-user` / `forbidden-user-narrow` | 拒绝态 | SSO后复测 |

### 构建与发布

| slug | 路径/状态 | 仍开放 |
|---|---|---|
| `build-apps-engineer` / `build-apps-narrow` | `/build/apps` | Figma、字段签字 |
| `app-detail-build` / `app-detail-build-narrow` | 应用详情 | Figma |
| `editor-channel` / `editor-channel-narrow` | 应用配置 | 真实引用、键盘/Figma |
| `publish-review` / `publish-review-narrow` | 发布审阅 | 真实发布/UAT |
| `build-releases` / `build-releases-narrow` | 发布历史 | 线上回滚非本期 |

### 资产、服务与设置

| slug | 路径/状态 | 仍开放 |
|---|---|---|
| `assets-engineer` / `assets-narrow` | `/assets` | R17真实能力范围 |
| `ontology-directory` / `ontology-directory-narrow` | 本体模型目录 | 真实B1组件、Figma、读屏 |
| `ontology-import` / `ontology-import-narrow` | 本体模型导入 | 真实B1导入、Figma、读屏 |
| `ontology-version-structure` / `ontology-version-structure-narrow` | 结构列表 | 真实B1版本、Figma、读屏 |
| `ontology-version-topology` / `ontology-version-topology-narrow` | 三元组拓扑 | 真实B1版本、Figma、读屏 |
| `ontology-version-validation` / `ontology-version-validation-narrow` | 导入校验 | 真实B1校验、Figma、读屏 |
| `ontology-version-graph` / `ontology-version-graph-narrow` | 全图概览 | 真实B1图谱、Figma、读屏 |
| `ontology-version-comparison` / `ontology-version-comparison-narrow` | 版本对比 | 真实B1对比、Figma、读屏 |
| `ontology-version-references` / `ontology-version-references-narrow` | 跨模型引用 | 真实B1引用、Figma、读屏 |
| `services-engineer` / `services-narrow` | `/services`宽/窄 | 真实采样、Figma |
| `settings-models` / `settings-models-narrow` | 模型只读 | R16/R17真实模型 |
| `settings-profile` / `settings-profile-narrow` | 个人资料宽/窄 | 真实身份 |
| `settings-general` / `settings-general-narrow` | 通用偏好宽/窄 | 真实偏好 |
| `settings-tenant` / `settings-tenant-narrow` | 企业设置 | 真实租户契约 |

### 治理与运维

| slug | 路径/状态 | 仍开放 |
|---|---|---|
| `governance-access` | 资源授权宽屏 | 真实主体/CAS |
| `governance-access-users` / `governance-access-users-narrow` | 企业用户宽/窄 | 真实身份 |
| `governance-access-groups` | 用户组 | 真实身份 |
| `governance-access-clients` / `governance-access-clients-narrow` | 应用与Agent身份宽/窄 | 真实身份、Figma |
| `governance-access-roles` | 角色 | 真实身份 |
| `governance-grants-narrow` | 资源授权窄屏 | 真实主体/CAS |
| `governance-audit` / `governance-audit-narrow` | 审计页 | 跨服务投递 |
| `governance-usage` / `governance-usage-narrow` | 用量页 | 非账单口径 |
| `governance-ops-settings` / `governance-ops-settings-narrow` | 运维设置 | 全员公告 |
| `governance-ops-exceptions` / `governance-ops-exceptions-narrow` | 异常CAS | Figma |
| `governance-ops-audit` / `governance-ops-audit-narrow` | 运维审计Drawer | 与治理审计边界复测 |

## 优先顺序

1. 获取缺失Figma node-id并完成逐页人工签收；
2. 在真实SSO、A/B/C、模型和MySQL环境复测角色导航与状态；
3. 执行完整键盘/读屏/axe与空错加载截图矩阵；
4. 联合UAT后再关闭R18/R22。

关联：[R02当前矩阵v1.45](r02-page-api-acceptance-matrix-v1.45.md) ·
[Figma映射](../../frontend/r18-figma-route-map.json) ·
[R18 manifest](../../frontend/r18-baselines/manifest.json)

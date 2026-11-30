# R02 列表与单对象页面状态矩阵（2026-11-30）

## 覆盖

在应用门户三态基础上扩展到认知资产、认知服务、治理身份四类列表、治理资源授权、
配置编辑器、通用偏好、模型配置、聊天会话、应用详情、发布历史和构建应用管理，
共23个路由、68个状态：

```text
/apps      empty / error / loading
/assets    empty / error / loading
/services  empty / error / loading
/governance/access?tab=grants empty / error / loading
/governance/access?tab=users empty / error / loading
/governance/access?tab=groups empty / error / loading
/governance/access?tab=clients empty / error / loading
/governance/access?tab=roles empty / error / loading
/governance/operations?tab=services empty / error / loading
/governance/operations?tab=settings empty / error / loading
/build/apps/channel-replenishment/edit error / loading
/settings/general error / loading
/settings/tenant error / loading
/settings/profile error / loading
/settings/public error / loading
/settings/models empty / error / loading
/apps/{app_id}/chat/{session_id} empty / error / loading
/build/apps/{app_id} error / loading
/build/apps/channel-replenishment?tab=releases empty / error / loading
/build/apps empty / error / loading
/governance/audit empty / error / loading
/governance/operations?tab=exceptions empty / error / loading
/governance/operations?tab=usage empty / error / loading
/build/apps forbidden（业务用户）
/governance/access?tab=users forbidden（应用开发者）
/settings/models forbidden（业务用户）
/apps denied（API授权撤销）
/build/apps denied（API授权撤销）
```

身份、运行时状态和偏好继续走真实 F/G；仅按页面精确拦截目标列表 API。

## 状态不变量

- Empty：显示“暂无可引用内容”或“当前没有可用应用”；
- Error：显示受控错误和重试动作，不叠加空态；
- Loading：显示加载指示，不提前显示空态；
- 故意注入的503仅精确豁免该测试请求的控制台错误，其它错误继续失败；
- 每态独立保存截图，机器报告记录 route/state/passed。

本轮修复：

- References 页在搜索防抖未完成时 `collection.loading=false` 而顶层 `loading=true`，
  导致加载阶段提前显示空态；
- 治理授权列表错误/加载阶段不应显示“没有匹配记录”；
- 企业用户、用户组、应用身份和角色列表分别验证三态；静态列表错误恢复入口为“刷新”，
  分页列表为“重新加载列表”，两处都必须可用且不能与空态叠加；
- 服务状态无模块时显示明确空态，仅在有记录时显示验证适配器说明；错误和加载阶段都不
  显示该空态。
- 公共配置列表保留企业公告范围说明和编辑入口；空/错/加载只改变记录区域，不向用户
  暴露接口或内部运行模式。
- 企业设置、个人资料和公共配置分别验证错误/加载；失败时保留分区结构和说明，字段
  保持不可编辑，恢复入口为“重试加载”；这三页不是数据列表，不伪造空态结论。
- 业务用户访问开发者模块、应用开发者访问管理员治理、业务用户访问管理员设置时均进入
  统一403页；目标模块不发专属API请求。该项只验证前端路由守卫，服务端Authorization
  仍须由真实身份和API权限用例独立验收。
- 应用门户与构建管理在允许进入页面后收到API 403时，显示“应用访问授权已撤销”和
  重试入口，不保留应用卡片、不显示空态。页面上的新建入口不代表已授权，创建请求仍须
  由服务端重新校验。
- 三态截图必须先切换至真实1280×720，不能沿用前一窄屏抽页视口；视口写入机器报告。
- 编辑器错误必须提供“重新加载草稿”，加载态只显示读取中；
- 设置页首个认证偏好请求与页面加载请求隔离，避免测试延迟污染全局偏好状态。
- 聊天进入失败时不显示输入框或消息，加载态只显示会话归属/发布/历史核对提示。
- 零消息会话显示“从一个业务问题开始”和输入框，不显示历史错误；低高度桌面视口下
  欢迎标题必须完整落在消息滚动区内，避免只存在于DOM却被输入区遮挡。
- 应用详情错误时只显示错误和重新加载，加载态不保留详情Tab或旧概览。
- 模型配置错误时显示受控错误和重试动作，不误显示无模型空态；加载态保持忙碌语义。
- 模型配置空态明确说明模型由服务端提供，且不显示无对象的“测试连接”操作或连接测试
  说明；错误/加载阶段都不显示空态。
- 发布历史错误/加载态不显示“尚无发布记录”；只读说明保留，错误动作可重试。
- 发布历史空态同时返回未发布应用头和零发布列表，避免“已发布但无记录”的矛盾证据；
  空态提供“完善草稿并开始发布”，不出现错误重试。
- 构建应用管理复用列表组件但使用 MANAGE 权限与工师身份，仍单独验证三态。
- 审计、异常、基础用量分别使用各自空态文案，不能共享 grants 证据。

## 验证

```text
npm run test:cognara                 159/159 PASS
vue-tsc --noEmit                     PASS
npm run build                        3459 modules PASS
真实 F/G + Chromium 全门禁            PASS
页面状态矩阵                          68/68 PASS
```

截图：

- [应用空态](artifacts/r02-apps-empty-1280.png)
- [应用错误](artifacts/r02-apps-error-1280.png)
- [应用加载](artifacts/r02-apps-loading-1280.png)
- [应用API授权撤销](artifacts/r02-apps-denied-1280.png)
- [资产空态](artifacts/r02-assets-empty-1280.png)
- [资产错误](artifacts/r02-assets-error-1280.png)
- [资产加载](artifacts/r02-assets-loading-1280.png)
- [服务空态](artifacts/r02-services-empty-1280.png)
- [服务错误](artifacts/r02-services-error-1280.png)
- [服务加载](artifacts/r02-services-loading-1280.png)
- [治理授权空态](artifacts/r02-governance-empty-1280.png)
- [治理授权错误](artifacts/r02-governance-error-1280.png)
- [治理授权加载](artifacts/r02-governance-loading-1280.png)
- [治理用户空态](artifacts/r02-governance-users-empty-1280.png)
- [治理用户错误](artifacts/r02-governance-users-error-1280.png)
- [治理用户加载](artifacts/r02-governance-users-loading-1280.png)
- [治理用户组空态](artifacts/r02-governance-groups-empty-1280.png)
- [治理用户组错误](artifacts/r02-governance-groups-error-1280.png)
- [治理用户组加载](artifacts/r02-governance-groups-loading-1280.png)
- [治理应用身份空态](artifacts/r02-governance-clients-empty-1280.png)
- [治理应用身份错误](artifacts/r02-governance-clients-error-1280.png)
- [治理应用身份加载](artifacts/r02-governance-clients-loading-1280.png)
- [治理角色空态](artifacts/r02-governance-roles-empty-1280.png)
- [治理角色错误](artifacts/r02-governance-roles-error-1280.png)
- [治理角色加载](artifacts/r02-governance-roles-loading-1280.png)
- [服务状态空态](artifacts/r02-governance-status-empty-1280.png)
- [服务状态错误](artifacts/r02-governance-status-error-1280.png)
- [服务状态加载](artifacts/r02-governance-status-loading-1280.png)
- [公共配置空态](artifacts/r02-governance-settings-empty-1280.png)
- [公共配置错误](artifacts/r02-governance-settings-error-1280.png)
- [公共配置加载](artifacts/r02-governance-settings-loading-1280.png)
- [配置编辑器错误](artifacts/r02-editor-error-1280.png)
- [配置编辑器加载](artifacts/r02-editor-loading-1280.png)
- [通用偏好错误](artifacts/r02-settings-error-1280.png)
- [通用偏好加载](artifacts/r02-settings-loading-1280.png)
- [企业设置错误](artifacts/r02-settings-tenant-error-1280.png)
- [企业设置加载](artifacts/r02-settings-tenant-loading-1280.png)
- [个人资料错误](artifacts/r02-settings-profile-error-1280.png)
- [个人资料加载](artifacts/r02-settings-profile-loading-1280.png)
- [公共配置错误](artifacts/r02-settings-public-error-1280.png)
- [公共配置加载](artifacts/r02-settings-public-loading-1280.png)
- [业务用户进入开发者模块被拒](artifacts/r02-permission-build-user-forbidden-1280.png)
- [应用开发者进入治理被拒](artifacts/r02-permission-governance-engineer-forbidden-1280.png)
- [业务用户进入模型配置被拒](artifacts/r02-permission-settings-models-user-forbidden-1280.png)
- [模型配置空态](artifacts/r02-settings-models-empty-1280.png)
- [模型配置错误](artifacts/r02-settings-models-error-1280.png)
- [模型配置加载](artifacts/r02-settings-models-loading-1280.png)
- [聊天错误](artifacts/r02-chat-error-1280.png)
- [聊天加载](artifacts/r02-chat-loading-1280.png)
- [聊天空态](artifacts/r02-chat-empty-1280.png)
- [应用详情错误](artifacts/r02-detail-error-1280.png)
- [应用详情加载](artifacts/r02-detail-loading-1280.png)
- [发布历史错误](artifacts/r02-releases-error-1280.png)
- [发布历史加载](artifacts/r02-releases-loading-1280.png)
- [发布历史空态](artifacts/r02-releases-empty-1280.png)
- [构建应用空态](artifacts/r02-build-apps-empty-1280.png)
- [构建应用错误](artifacts/r02-build-apps-error-1280.png)
- [构建应用加载](artifacts/r02-build-apps-loading-1280.png)
- [构建应用API授权撤销](artifacts/r02-build-apps-denied-1280.png)
- [审计空态](artifacts/r02-governance-audit-empty-1280.png)
- [审计错误](artifacts/r02-governance-audit-error-1280.png)
- [审计加载](artifacts/r02-governance-audit-loading-1280.png)
- [异常空态](artifacts/r02-governance-exceptions-empty-1280.png)
- [异常错误](artifacts/r02-governance-exceptions-error-1280.png)
- [异常加载](artifacts/r02-governance-exceptions-loading-1280.png)
- [用量空态](artifacts/r02-governance-usage-empty-1280.png)
- [用量错误](artifacts/r02-governance-usage-error-1280.png)
- [用量加载](artifacts/r02-governance-usage-loading-1280.png)

机器报告见 [r02-list-state-matrix-v1.json](fixtures/r02-list-state-matrix-v1.json)。

## 边界

这仍是本地受控HTTP故障，不是真实DNS/超时/数据库故障；没有覆盖全部页面、真实身份、
真实A–E、人工读屏、Figma签收或生产UAT。`EMPTY_ERROR_LOADING_ALL_STATES`继续开放，
R02不关闭。

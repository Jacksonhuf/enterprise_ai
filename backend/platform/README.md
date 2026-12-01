# Platform API：F / G

本目录是 enterprise_ai 中 F 应用构建与运行、G 横向治理的 Go 后端位置，对应部署单元 platform-api。

仓库包含独立的 `cmd/cognara-dev` 验证入口。根目录的 `make bootstrap` 导入固定版本
的 WeKnora 正式宿主源码，并应用仓库维护的补丁。

## 目录职责

- internal/platform/applications：F1/F2/F3，标准应用、模板副本、四组配置、不可变发布、会话绑定及 Turn 引用。
- internal/platform/governance/authorization：G1 资源授权，默认拒绝。
- internal/platform/governance/delegation：G1 可信用户与应用/Agent上下文、服务间委托。
- internal/platform/governance/audit：G2 关键事件、幂等去重及原审计适配。
- internal/platform/governance/operations：G4 基础配置、状态、异常和基础运营。
- internal/platform/connectors/cognitive：调用 A/D/E 的 HTTP 客户端，不实现 A—E。
- internal/platform/adapters/runtime：适配已有 Agent、Session、身份与审计。
- internal/platform/adapters/host：正式宿主的应用会话路由边界。
- cmd/server、internal/router、handler、container、middleware、types、agent/tools：预留上游复用接入位置。
- migrations：仅本服务拥有的数据迁移。

G3后置，不建立空服务。F/G共用一个Go后端；前端独立位于仓库根目录 frontend/。

正式宿主的 Agent 问答、消息加载、续流、停止、会话详情和重命名路由在原有访问检查后
识别 F/G 生成的 `session_` 加 24 位小写十六进制字符的会话 ID。宿主可通过
`RouterParams.ApplicationSessions` 注入进程内 F/G 处理器。该处理器负责解析正式身份
和检查会话权限，响应直接返回调用方。当前容器尚未提供该处理器，应用会话请求返回
HTTP 503。原生 UUID 会话继续由 WeKnora 处理，原生知识问答也会拒绝 F/G 会话 ID。
旧版自定义会话 ID 不在此格式识别范围内。

应用会话创建、轮次恢复和工具执行查询是 F/G 专用入口，经过正式宿主访问检查后交给同一
处理器。带 `app_id` 的会话列表查询也由 F/G 处理。宿主可在解析路由前通过
`api.RegisterFormalSessions` 注册容器提供者。构造需要显式配置 F/G 存储、认知客户端
和宿主身份解析函数，并关闭演示身份。

`make check-host-session-live-fg` 使用正式宿主入口、临时存储和本机 A–E 夹具运行
应用会话冒烟测试。测试进程通过真实宿主登录获取主体，再映射到隔离的 F/G 测试租户。

## 后续实施约束

复用已核查上游运行链路，不再实现第二套模型、消息或会话系统。先确认上游 Go module 与许可证，再导入源码；目录功能命名不要求立即改写上游 import。

应用保存不等于发布；发布不等于授权。每轮记录实际应用发布版本，已有 Session 下一轮使用最新发布。D3证据和G2审计分别管理。不得跨库直接操作 A—E 的数据表。

依据：FG_Service_and_Repository_Architecture_v1.1、FG_AE_Interaction_Contracts_v0.2、Enterprise_AI_WeKnora_UI_Standard_v1.0。

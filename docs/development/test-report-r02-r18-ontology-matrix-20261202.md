# R02/R18 本体工作台矩阵测试报告（2026-12-02）

## 范围与边界

- 归属 F/G 前端与 Go BFF；未修改 `ontoexec/` 或 `modules/ontologymodel/` 的 A/B 实现。
- 前端只调用 `/api/v1/cognitive/authoring/*`，由 Go BFF 转发到 A/B 契约，不直连 A/B。
- Chromium 中的本体成功数据由页面级 Mock 提供，证明前端状态和接口路径，不证明真实 A/B
  组件、真实身份授权或生产部署。

## 覆盖

- 路由：`/assets/ontology-models`、`/assets/ontology-models/import`、
  `/assets/ontology-models/:domain/:model/versions/:version`。
- 页面：目录搜索/版本结果、导入、结构列表、三元组拓扑、导入校验、全图概览、版本对比、
  跨模型引用；每项包含 1280×720 与 390×844 窄屏抽页。
- 交互：对象列表 ArrowUp/ArrowDown/Home/End roving focus、六个页签键盘可达、
  目录/版本加载、目录检索拒绝后重试、版本拒绝后重试、引用输入校验和成功记录。
- BFF：8 个 A1/B1 编制路径的请求方法、授权头、内容类型、请求体和上游路径；
  非构建角色在访问上游前返回 403；未配置上游返回 503；422 校验响应透传；
  非 JSON 上游响应返回 503。

## 结果

- R02 矩阵：17 个 F/G 设计条目、3 个 B1 补充映射、66 个 R18 抽页、31 个唯一 API。
- Chromium：66/66 抽页及原业务主流程通过，无组件/运行时错误。
- PNG 基线：66/66 通过，当前自比对差异为 0%。
- 前端静态/单元：181/181 通过；`vue-tsc` 通过；Vite 构建 3486 个模块通过。
- Go BFF 专项：`go test -tags=nomsgpack ./internal/platform/api -run 'TestABCAuthoring' -count=1`
  通过。

## 未关闭

- 真实身份/JWKS/组角色/撤权：R09/R10。
- 真实 A/B 服务地址、授权目录、TTL 包和跨模型目标：R11/R12。
- Figma 新路由 node-id 与人工像素签收、读屏验收。
- 生产 MySQL、多机、TLS、SLO、故障矩阵和联合 UAT：R05–R08、R20–R22。

机器证据：

- `docs/development/fixtures/r02-page-api-acceptance-matrix-v1.45.json`
- `frontend/r18-baselines/manifest.json`
- `docs/development/artifacts/r02-state-matrix-ontology.json`
- `docs/development/artifacts/r02-keyboard-matrix-ontology.json`

# BE-01 后端工程约定

本约定依据总体技术架构 V0.3 §8.2–8.5、工程参考 ENG-01—10、ENG-INT-01—10 及 BE-01 V1.0.1。当前代码落点为应用入口和健康路由。其余条款用于约束后续模块接入。

## 应用入口与 HTTP 层

`backend/src/cognitive_platform/main.py` 初始化日志、创建并导出 `cognitive_platform.main:app`，通过 `include_router` 显式装配路由。`api/health.py` 承载现有 `GET /health`，返回 HTTP 200 和 `{"status":"ok"}`，用于检查应用存活。

HTTP 层负责请求解析、校验和响应转换。业务操作进入所属模块的公开 Application Service。业务数据写入权威归所属模块，应用装配层只负责技术接入。数据库初始化和迁移由独立命令显式执行。

## 模块内分层与依赖

| 层 | 职责 |
|---|---|
| API Interface | 接收和校验 HTTP 请求、调用用例、转换响应 |
| Application Service | 组织用例、调用领域规则及公开接口、协调持久化边界 |
| Domain | 所属模块的业务模型、规则与不变量 |
| Infrastructure | 实现技术 Port，封装所属模块的持久化和第三方组件适配 |

调用从 API 进入 Application 和 Domain。基础设施通过实际用例所需的接口接入，Domain 不依赖 HTTP 或数据库实现。简单模块可以合并层次，有真实用例时再创建目录和接口。

A—G 在同一个 Python 后端内协作。跨模块仅通过公开 Application Service、Port 或 Contract 同进程调用。禁止 HTTP 回环、循环依赖、直接访问其他模块的 Repository、ORM 或表。第三方适配归实际使用模块。各模块拥有自身数据写入权威，MySQL 平台元数据与模拟业务事实保持逻辑隔离。`shared/` 只承载通用技术类型、错误和工具。

## 契约与安全

`contracts/` 承载经批准的跨模块和前后端契约。BE-02 承接公开业务 Port、错误、可信身份上下文及版本机制，具体字段按正式确认流程确定。

所有受保护业务接口都须执行 G1 可信真实用户与 Application/Agent 双身份、默认拒绝和实际数据访问范围检查。组件服务身份用于底层连接。凭据不得进入契约、日志或执行证据。当前 `/health` 只返回存活状态。

## 验证

单元测试验证本地行为并隔离真实凭据。契约测试验证公开接口及兼容规则，跨模块变更需有契约测试。集成测试验证实际协作边界，真实组件 PoC 记录具体组件版本、固定数据、预期结果和实际结果，包括适用的拒绝、版本冲突和故障场景。区分 PASSED、FAILED、NOT_RUN、BLOCKED 和 NOT_VERIFIED，测试替身和示例不能替代真实组件证据。

BE-01 使用项目 `.venv` Python 3.13.8 与现有 FastAPI。FastAPI 的正式参考状态仍为 CANDIDATE，平台统一 Python 版本策略保持待定。

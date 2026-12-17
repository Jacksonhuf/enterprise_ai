# T04-01 当前 Worktree、A/B/C 代码基线与本地运行环境只读盘点报告

任务版本 v1.0 · 2026-12-10，北京时间约 01:03–01:05 · Codex 窗口 2  
主机为 Windows 11 家庭版 64 位，Build 26300。工作目录为 `C:/enterprise-cognitive-platform`。

**已确认**。当前工作树正确关联团队仓，A/B/C 提交树与团队 `main` 一致。本次盘点的两个项目目录均没有实际 `.env` 或 Python 虚拟环境。Windows MySQL 服务正在运行。当前项目连接、目标库、应用权限及真实 Ontop/Neo4j 链路均未验证。仅新增本报告。

## 1. Git 基点和文件归属

| 对象 | 分支和 HEAD | Git common directory | 初始工作区 |
|---|---|---|---|
| `C:/enterprise-cognitive-platform` | `codex/t04-abc`，`864aaa7da24b1bcc665bca649336354cd75dcd06` | `C:/team-project/.git` | `git status --short --untracked-files=all` 无输出 |
| `C:/team-project` | `main`，同一 HEAD，本地 `origin/main` ahead/behind 均为 0 | `C:/team-project/.git` | 已有 4 个未跟踪文件。T04-00A、T04-00B 报告各一份，以及 `issue-406-373-runtime-flow.html`、`issue-406-373-so1002-pilot-report-2026-12-07.md` |
| `C:/enterprise-cognitive-platform.pre-worktree-archive` | `codex/abc-optimization-v1`，`f7c01a83909a99fbb5ae10c01b6229615832b819` | 原归档自身的 `.git` | 71 个未跟踪文件。未见暂存或已跟踪文件改动 |

- `git worktree list --porcelain` 证实当前路径登记在团队仓下。另有两个已登记但路径缺失的历史条目，保持原状。当前 `main...HEAD` 左右计数为 `0 0`，提交根 Tree 相同，为 `685aa6e6e48e37d883371f5a74c7b280d1e0ae68`。A/B/C 子树 `HEAD:modules/ontologymodel` 为 `37e1d9dd67c38b689360f457c3b9da37a6695eff`。截至本地引用的复核结果一致，本轮未 Fetch。
- HEAD 最后提交为 2026-12-09 22:00:15 的 #416 合并。A/B/C 路径最后变更为 2026-12-09 12:40:52 的 `239f816`（#415，B1 限定范围的模型发现）。
- T04-00B 记录的 673 个归档条目、173 份文档 SHA-256 为历史验收证据。本轮重新核对归档 HEAD、Tree `a232fd72def531edeeb8396a30ffa673f7e88d00` 和工作区状态。再读旧优化任务书时应从原归档取得。 [T04-00B 报告](../../../../team-project/docs/07-optimization/06-execution-records/T04-00B_团队仓快进同步与Worktree建立报告.md) · [当前正式设计索引](../../00_current_project_baseline_index.md)

## 2. 虚拟环境、配置文件和依赖

### 2.1 虚拟环境和工具

| 位置或组件 | 结果 |
|---|---|
| 当前工作树 | 根、`backend`、`modules/ontologymodel` 及其 `backend`、`ontoexec`、`backend/platform`、`frontend` 的常见 `.venv`、`venv`、`env` 等目录均未发现。非缓存路径中未发现其他 `pyvenv.cfg` |
| T04 原独立归档 | 根及已有的 `backend` 未发现同类虚拟环境目录或其他 `pyvenv.cfg` |
| 更早的 12 月 7 日归位归档 | 补充定位到 `C:/enterprise-cognitive-platform-archive/pre-optimization-root-20261207-154317-f5948cd118764c3bbcc9b27f206c0ac6` 中的 `.venv/pyvenv.cfg` 和 `.env`。仅查 `.env` 存在性。配置显示 Python 3.13.8，基础解释器是系统 Python313，生成目标仍指向原 `C:/enterprise-cognitive-platform/.venv`。此环境可能含旧启动器绝对路径，当前任务未执行其解释器或验证迁移可用性 |
| 当前系统解释器 | Python 3.13.8，未激活虚拟环境。仅通过包元数据确认系统已装 RDFLib 7.6.0。本次未发现 FastAPI、Uvicorn、pytest、mysql-connector-python、python-dotenv、Neo4j Python 驱动及 opentelemetry-api |
| 其他工具 | 检测到 Temurin JDK 17.0.20.1、Node 24.22.3 和已存在的 pnpm 回退入口。Go、npm、uv 未在本次 PATH 找到。Go 宿主 `go.mod` 声明 1.26.0，D/E 独立 `pyproject.toml` 要求 Python ≥3.10。未运行包管理器 |

当前 A/B/C `requirements.txt` 与原独立归档相比新增 `opentelemetry-api==1.45.2`。当前声明的关键依赖还有 FastAPI 0.161.1、Uvicorn 0.54.0、pytest 9.1.1、mysql-connector-python 26.7.0、python-dotenv 1.2.4、RDFLib 7.6.0 和 Neo4j Python 驱动 6.4.1。依赖声明、已安装包和组件验证状态分别记录。 [A/B/C 启动与测试说明](../../../modules/ontologymodel/README.md) · [依赖清单](../../../modules/ontologymodel/requirements.txt)

### 2.2 项目配置文件元数据

两个目标目录均未发现实际 `.env`、非模板 `.env.*`、`*.local`、实际 Ontop properties 或匹配的证书/密钥候选。已检查隐藏文件。枚举跳过 Git 内部、第三方依赖及缓存目录。配置模板的大小、最后写入时间及原始字节 SHA-256 如下，时间为北京时间。未读取任何实际 `.env` 或密钥内容。

| 所属目录及相对路径 | 字节 | 最后写入 | SHA-256 |
|---|---:|---|---|
| Worktree `modules/ontologymodel/.env.example` | 323 | 2026-12-10 00:42:11 | `62be55af586a162d3dff6ae889a5d416c1bafcdc1991069b61ac81e1f3652ec1` |
| Worktree `ontoexec/.env.example` | 1849 | 2026-12-10 00:42:12 | `5caeacd68d6fe276b38dc0637a3cea0b7de20756f6660635d00446482c2e34cf` |
| Worktree `deployment/preprod/authkit.env.example` | 1244 | 2026-12-10 00:42:10 | `6233358f8bb9d0eec3bd8d03dd771050ad6ad88b1a0c6c5d6ad69d288e5218e0` |
| Worktree A/B/C `scripts/data_prep/be04/mysql.env.example` | 233 | 2026-12-10 00:42:12 | `a3aeff592927e1393d11621c1f4c010cf6cab4553b1b9e6a0c3cfe8592ad668a` |
| Worktree A/B/C `scripts/data_prep/be04/neo4j.env.example` | 252 | 2026-12-10 00:42:12 | `0061c13b0cea29988c0cc4b64de7988e111fae05a13ca001211717e4d2af8de5` |
| Worktree A/B/C `scripts/poc/be05/A.properties.example` | 147 | 2026-12-10 00:42:12 | `ba1feba2d9625c7cb3afa76ca15e16b5a1bca61a6189a524acf4edf62afaea95` |
| Worktree A/B/C `scripts/poc/be05/B.properties.example` | 148 | 2026-12-10 00:42:12 | `9a45a1dbaa1c0e14e1f97f8d8106d96a1db92a581ceb87ec8ee26aaea5f8fd26` |
| Worktree A/B/C `scripts/poc/be10/ontop.properties.example` | 275 | 2026-12-10 00:42:12 | `235afb34ad97dfb650eba4dc7b5377427a5f620bfeceb220232ce1ab84e946b4` |
| 原独立归档 `.env.example` | 312 | 2026-12-07 13:17:03 | `a6e0f46f9cb8f9e289f9d36d36b9c288fb62ac4f1c079edcb5d61f6179712950` |
| 原独立归档 `scripts/data_prep/be04/mysql.env.example` | 225 | 2026-12-07 13:17:03 | `502411f57450424640d18860d8e98bbf7bafc9a4b23232e7de6b82871054522c` |
| 原独立归档 `scripts/data_prep/be04/neo4j.env.example` | 242 | 2026-12-07 13:17:03 | `adc10c1eb86dcfc9164cfbcf9962bc2cc486090aa615228f42934997e638a99e` |
| 原独立归档 `scripts/poc/be05/A.properties.example` | 143 | 2026-12-07 13:17:03 | `6d328cef9572b07e10951968fcc31df7f41610d4eb3886d01cd3d7f27b0f347c` |
| 原独立归档 `scripts/poc/be05/B.properties.example` | 144 | 2026-12-07 13:17:03 | `9edc4998e7cde2b51108fd084b88c0fa4033e1a9a193e4253f8bc20498716d39` |
| 原独立归档 `scripts/poc/be10/ontop.properties.example` | 269 | 2026-12-07 13:17:03 | `ba7e907f7c9e1f5be57fe738cb36c5ed918143d7cb88356df57485345592e5f9` |

表中 Worktree A/B/C 相对 `modules/ontologymodel`。仓内 `modules/ontologymodel_backup_20261125` 的五个同名 BE-04/05/10 示例在核查时与当前子项目的对应文件大小、时间和摘要一致。原独立归档的六个对应模板经内存 LF/CRLF 归一化后与当前 A/B/C 模板逐个相同。

### 2.3 配置来源和启动接缝

| 层级 | 已确认 |
|---|---|
| 当前进程、Windows 用户、Windows 机器 | 仅检查变量名称是否存在。三个范围均未发现 `VIRTUAL_ENV`、`PYTHONPATH`、`MYSQL_HOST/PORT/DATABASE/USER/PASSWORD`、`NEO4J_HOME`、`NEO4J_URI`、`DOCKER_HOST`、`TRUSTED_HOST_ADAPTER/ENV/JWKS_URL`、`ABC_C2_MANIFEST_FILE`、`WEKNORA_ENV_FILE`、`ABC_BASE_URL`、`FG_CATALOG_MODE`、`DE_C2_MODE/URL`、`DE_A4_MODE/URL` 或 `COGNARA_MYSQL_DSN`。覆盖范围为本次进程和所查注册表键。独立启动会话可有不同配置 |
| A/B/C 项目 | `config.py` 调用 `load_dotenv()`，README 以模块根 `.env` 作本地配置。默认 MySQL 主机/端口为 `127.0.0.1:3306`，库名和账号凭据仍需配置。根与模块的实际 `.env`、`.venv` 经过 `git check-ignore` 均为本地条目 |
| 受信宿主 / 外部凭据 | `trusted_host.py::app_from_env` 读取 `TRUSTED_HOST_ADAPTER`、`TRUSTED_HOST_ENV`、身份发行方、受众、JWKS 等配置。预生产适配器由 `ABC_C2_MANIFEST_FILE`、`ABC_PREPROD_POLICY_FILE`、`ABC_PREPROD_APPROVAL_FILE` 等显式供给配置，凭据由受管配置或宿主注入。C1 仅存 `credential_ref`。本次未打开外部清单、密钥或 Secret 服务 |
| Docker / 部署 | Docker 当前 context 为 `desktop-linux`。只查容器列表，未读容器变量。仓内有 `deployment/preprod` 的 systemd 配置、Ontop 回环防火墙和验收脚本。本次未在所查仓库配置中发现作为当前 A/B/C 本地启动必选项的 Compose 文件 |
| 消费者 | Python D/E 由 `ontoexec/app/compat_api.py` 等启动并按模式接 C2、G1 或 A4。Go F/G 的开发入口位于 `backend/platform/cmd/cognara-dev`，走 ABC HTTP connector。前端经 `frontend/package.json` 与 `vite.config.ts` 启动，Cognara 页面调用 Go 平台 API |

普通 A/B/C 的 README 启动入口为 `python -m uvicorn cognitive_platform.main:app --app-dir .\backend\src --host 127.0.0.1 --port 8000`（从模块根执行）。受信的 A4 Bundle 和 C2 查询还需宿主装配，基本 HTTP 启动与完整联调应分开验收。本轮未运行启动命令。 [配置入口](../../../modules/ontologymodel/backend/src/cognitive_platform/config.py) · [受信宿主](../../../modules/ontologymodel/backend/src/cognitive_platform/trusted_host.py) · [仓库 Makefile](../../../Makefile)

## 3. 本机组件及复用条件

| 组件 | 安装证据 | 运行、监听与项目绑定 | 应用验证 |
|---|---|---|---|
| MySQL | Windows 登记 MySQL Server 8.4，版本 8.4.11，安装程序为 `C:/Program Files/MySQL/MySQL Server 8.4/bin/mysqld.exe`，文件版本 8.4.11.0 | `MySQL84` 为 Running、Auto，服务 PID 5844，子进程 PID 8016 在 `::` 监听 3306/33060。当前代码默认 `127.0.0.1:3306`，未找到可为本次启动选择实际目标库及账号的配置 | NOT_RUN。推断现有实例可作为候选，待验证目标元数据/事实库、权限、迁移状态和 IPv4 连接 |
| Neo4j | PATH、已登记产品、Windows 服务及常见安装路径均未发现当前安装证据。历史 BE-04 报告记载 Neo4j Community 5.26.32 | 检查时无 Neo4j/Java 运行进程，7473、7474、7687 无监听。未找到当前连接配置 | NOT_RUN。安装位置和当前复用方式未确认，不能把历史实测当作当前运行证据 |
| Ontop | `C:/ontop/ontop.bat` 和 `C:/ontop/lib/ontop-cli-5.5.0.jar` 存在，文件名标明 5.5.0 | 检查时无 Java 进程，8080、18730、28710 无监听。未发现本地实际 properties 或部署绑定，未调用 CLI 启动 | NOT_RUN。需受信部署/放行、A5 映射、C2 ACTIVE 配置、C1 来源和独立只读数据账号 |
| Docker | Windows 登记 Docker Desktop 4.96.2，Docker CLI 29.9.2 | `docker ps -a` 退出 1，`dockerDesktopLinuxEngine` 命名管道不存在。本次未见相关进程，容器存在性/镜像/状态不可确认，23317 无监听 | NOT_RUN。当前无法利用 Docker 运行验收 |

以上是本机查询所得。辅助端口 8050、8033、8034、18080、18082、18085 也未见监听。未扫远程地址、未连接 3306/7687、未查询数据库、未调用应用探活。 [历史 Neo4j 执行报告](../../../modules/ontologymodel/docs/development/reports/BE-04_execution_report_20261120.md) · [历史 C2 预生产验收](../../development/test-report-c2-preprod-execution-20261205.md)

## 4. A/B/C 当期源码、接口和数据归属

依据仓库根及模块 `AGENTS.md`、模块 README、正式设计索引和当前源码核对。以下相对源码路径从 `modules/ontologymodel/backend/src/cognitive_platform` 起算。历史备份 `modules/ontologymodel_backup_20261125` 未纳入当前代码口径。

| 能力 | 当前已实现的代码证据 | 契约、数据权威及待确认 |
|---|---|---|
| A4 发现与上下文 | `domains/a_assets/a4_service.py::A4Service.discover/get_context/get_context_bundle`。两条 GET 为 `/api/a4/assets`、`/api/a4/assets/{asset_id}/context`。受信宿主额外挂载 `POST /api/a4/context-bundle`，`a4_consumer.py` 定义 Exact、请求、投影和错误模型 | BE-09、BE-12、`a4.context-bundle.consumer.v1.md` 及其 JSON Schema。A4 的 `a4_mysql.py` 维护搜索投影，专业定义通过端口读取。当前未发现个人归档的 `assess_context_bundle` 独立三维评估入口 |
| A5 Mapping | `A5Service.create/validate/publish/list` 和派生输入供给，`a5_associations.py` 管理普通关联 | BE-05。A5 的 `a5_mysql.py` 写 Mapping、发布状态和操作流水。C2 通过派生输入生成运行配置。#391 的通用候选完备性及受信投影仍需签认 |
| B1 语义资产 | `B1Service.import_package/discover_models/list_versions/compare_versions`、`b1_rdf.py`、`b1_worker.py`。受信 `authoring_rest.py` 提供 `POST /api/b1/model-imports`、模型发现、版本浏览、引用、图概览和比较，另有 A1 资产登记入口 | BE-03。B1 的 `b1_mysql.py` 管理模型、版本、审核和索引，TTL 包保留语义权威。#415 已进入本地 HEAD。真实模型导入与身份范围本轮未跑 |
| B2 业务知识 | `B2Service` 提供术语冲突、精确版本和定义读写，`b2_model.py` 支持术语、指标、规则及现有表达 | BE-11。B2 的 `b2_mysql.py` 管理定义和版本。未发现个人归档的 `NamedFact`、`EvidenceRuleExpression`、`MaterializedMetric` 或 `metric_paths`。合接需保留 v1 兼容和确定性消费边界 |
| B3 专业知识 | `b3_service.py::B3Service.for_kind`、`b32_service.py::CategoryService`、分类模型和精确版本读取。经验、方法、判断、决策、行动五类有代码及 A4 投影 | BE-13/13-1。B3/B3.2 由本域仓储管理，旧 B3.2 历史迁移单列。与 A4 局部依赖及就绪语义的统一待评审 |
| C1 资源 | `C1Service.register_source/register_resource/list_resources`。模型覆盖关系、图、文档和派生资源元数据 | C1 Contract。C1 的 `c1_mysql.py` 写来源、资源和关系。服务仅记录 `credential_ref`，登记不能证明组件链路可用 |
| C2 关系语义访问 | `C2Service.prepare_runtime_config/validate_runtime_config/activate_runtime_config/execute_semantic_query`。 `c2_obda.py` 派生配置，`c2_ontop.py` 适配。受信 `POST /c2/v1/semantic-query` 校验 `QueryRequest`，返回实际配置、`call_id`、`scope_ref`、`has_more` 及可选提交 SPARQL 摘要 | BE-10、BE-08、INT-02。 `c2_mysql.py` 持久化候选与 ACTIVE 状态。未发现个人归档的 `execute_materialized_result`、`execute_fact_projection`、`execute_common_fact_reads`。分页结束与多读共同快照是不同证据 |

### 4.1 宿主、权限和跨模块访问

- `main.py` 挂载 health、A4 基础路由、authoring 和 ABC-VAL。 `composition.py::compose_api` 与 `trusted_host.py::create_app` 按受信绑定挂载 consumer/C2。 `abc_provider.py::build_abc_providers` 装配各域自己的 Repository，并投影 A4、C2 与治理接口。B1/B2/B3/C1 的服务与完整公共 HTTP 暴露是独立的核查维度。
- Go `internal/platform/connectors/abc/client.go` 调用两个 A4 GET 及 Bundle POST，`api/a4_selector.go` 构造运行时客户端，`api/abc_authoring.go` 代理 A1/B1。前端 `frontend/src/cognara/views/References.vue` 和 `assetContextPresentation.ts` 有对应消费证据。D/E 的 `asset_resolver.py` 读取 A4 Context，`adapters_http.py` 与 `c2_inproc.py` 消费实际 C2 回执。只确认源码接线，未验证部署和端到端调用。 [团队联调运维说明](../../development/fg-abc-de-ops.md)
- 领域代码用 AST 检出 13 组跨域 `from ... import` 模块引用，主要是模型、应用服务和 G1 端口。未发现直接跨域导入 `*_mysql`、Repository 或 ORM 的路径。专门检查宿主适配仍发现边界例外。 `preprod_c2.py::PreprodC2Ports.read` 直接读取 C1 的 `c1_source/c1_resource` 及关系库 `information_schema`，另读 C2 状态。 `weknora_preprod_host.py` 直接查询 SQLite `auth_tokens`、B1 审核表和启动检查中的 `a1_asset`。这些路径是候选拓扑审查点，应确认能否改走拥有方公开端口及最小权限。未见该抽查路径跨域直接写入。静态结果不证明动态权限或所有 SQL 路径。
- 正式架构的 Python 模块化和跨域公开服务规则仍有效。当前 ABC Python、D/E Python 与 F/G Go 的既有宿主接线作为当前工程证据，部署拓扑和上述预生产直读边界需负责人确认。主线已见旧授权投影、A4 v1、B1 范围限制和 C2 兼容回执。新规则解释、共同快照、统一 A4 就绪契约及实际 G1/G2 核验均属后续工作。 [正式技术架构](../../03-architecture/03_platform_technical_architecture_consolidated_v0.3.md) · [团队 #391 契约收口](../../development/issue-391-abc-execution-contract-review-report.md)

### 4.2 测试、迁移和 Seed

- `git ls-files` 实计 A/B/C 的 `test_*.py` 57 份，含单元 20、契约 26、集成 11。样例包括 `test_a4_consumer_bundle.py`、`test_authoring_rest.py`、`test_be11_contract.py`、`test_be131_b3_contract.py`、`test_int02_abc_provider.py`、`test_be10_c2_runtime.py`、`test_preprod_c2.py` 及 MySQL 集成测试。
- 模块迁移目录 17 个 SQL 和 1 个 B3.2 复制脚本。 `scripts/seeds/a1_minimum_trusted.py`、`a1_seed_mysql.py`、`c2_minimum.py` 为现有种子或准备入口。仓库 `make check-abc-seed`、`make check-abc-composition` 与模块 README 的 `python -m pytest` 对应检查在场。集成测试依赖实际服务、受控凭据、已存在的目标库及批准的写入范围。
- **NOT_RUN**。本任务优先静态盘点。未执行 pytest 或 `--collect-only`，以免缓存和导入副作用。未执行 Go/前端测试、安装型 Makefile 目标、Seed、迁移、HTTP 或真实组件验证。既有历史报告可作为对照输入。

## 5. 结论与最小恢复动作

| 状态 | 事项 |
|---|---|
| 已确认 | Worktree 正确关联，当前源码与团队 `main` 一致。两个目标项目目录都缺实际本地配置与虚拟环境。MySQL 已安装并监听，Ontop 安装工件存在。Docker 引擎查询失败 |
| 推断 | 已运行的 MySQL 可作为隔离本地验证候选。更早归档的虚拟环境记录旧目录，其启动器/依赖无法凭目录存在推定可复用。Neo4j 仅在选定图场景中成为前置 |
| 未验证 | 新工作树的数据库登录、库表与数据、授权、应用连接。Neo4j 当前安装位置，Docker 容器状态，Ontop 实际部署、端口连通及 C2 ACTIVE。真实 A/B/C、D/E、F/G 及 G1/G2 联合状态 |
| 需要用户确认 | 先选择要恢复的场景（基础 HTTP/离线、真实 MySQL、C2 联调或图场景），指定隔离库及可用的最小权限凭据来源。预生产直接读表与目标拓扑由相关负责人确认 |

1. 若只恢复基础 HTTP 与离线测试，经批准后在当前 A/B/C 模块目录新建隔离虚拟环境，使用 Python 3.13.8 和模块固定依赖。依赖安装和服务启动分别按授权执行。先验不写库的启动和离线测试。
2. 若恢复真实 MySQL，在用户确认的目标元数据/事实库及账号上重新设置本地配置，只引用授权的安全凭据来源。先授权最小连接验证，再独立审阅可能写入数据的迁移、Seed 和集成测试。避免将旧环境目录或旧归档 `.env`直接覆盖进新工作树。
3. 需要 C2、Neo4j 或 Docker 时，分别确认是否使用现有 Windows 组件或隔离运行环境，确定授权、部署证据和端口后再启动。G1/G2、A4 Bundle、C2 ACTIVE、真实应用连接单列验收。

## 6. 命令及只读边界

| 实际执行 | 结果 |
|---|---|
| `git rev-parse`、`git branch --show-current`、`git status --short --untracked-files=all`、`git worktree list --porcelain`、`git rev-list --left-right --count main...HEAD`、`git diff --quiet main HEAD` | 取得分支、HEAD、Tree 和基点对齐证据。Git 检查使用 `GIT_OPTIONAL_LOCKS=0` |
| `rg --files --hidden --no-ignore`、`Get-ChildItem -LiteralPath`、`Get-Item`、`Get-FileHash -Algorithm SHA256`、`git check-ignore` | 配置路径及模板摘要可核，两个指定项目未发现实际本地配置或虚拟环境。证书/密钥候选仅允许做存在性检查 |
| `Get-Command`、`python -I -B` 导入包元数据和 AST、`node --version`、`docker --version`、`docker context show`、`docker ps -a --format …`、Windows 进程/服务/产品和 TCP 监听查询 | 取得实际工具、端口和代码证据。Docker 列表退出 1。未启应用、组件或测试 |
| 省略的动作 | 未执行写入型命令、环境恢复或 SQL，未开启组件，未进行登录、迁移、用户权限校验、Seed、Git 历史变更或远程同步 |

交付指定报告的上级专题目录在任务开始时不存在，仅为该报告建立所需父目录。附件指定的“任务文件”未额外创建。当前工作树的唯一新增文件为本报告，业务源码、配置、其他文档和共享环境均无本轮修改。

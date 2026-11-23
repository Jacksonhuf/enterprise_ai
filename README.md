> **数据库选型更新（2026-11-16）**：F/G生产关系数据库确定采用MySQL，与A—E统一。当前提供JSON/SQLite/PostgreSQL及MySQL过渡验证适配，MySQL正式关系表仍待实现。架构边界、实施顺序与验收见[数据库决议](docs/architecture/fg-database-decision.md)。以下PostgreSQL命令及测试记录仅表示现有验证能力。

# Cognara · enterprise_ai

企业认知平台 F/G 开发仓库。采用 Vue 3 / TypeScript / TDesign 前端与 Go 后端，通过固定版本脚本导入 WeKnora 源码，在功能目录内扩展应用、治理和业务服务适配。

MySQL关系模型与只读应用迁移预检见[关系模型设计](docs/architecture/fg-mysql-relational-design.md)。本轮尚未切换schema3。

后续任务与验收入口：[F/G剩余任务与开发测试计划](docs/development/remaining-work-and-delivery-plan.md)；**D/E 真实联调队列**见 [fg-de-integration-roadmap](docs/development/fg-de-integration-roadmap.md)。按任务ID记录每轮实现、测试证据与外部依赖。

## 本次可运行范围

- 应用列表、空白/模板创建、四组配置、保存草稿、发布检查、不可变发布历史。
- 发布应用创建会话、供应链场景对话、结构化结果、来源证据、当前应用历史对话。
- 资源授权新增/撤销、企业身份视图、真实审计记录、基础用量、服务状态。
- Cognara 蓝色视觉主题、可折叠侧栏、左下账户、按角色显示入口。
- 资产与服务授权目录；配置页的只读连接状态及个人非敏感偏好保存。

**这是本地契约验证版本，尚不是完整产品。** 认知业务默认应接 **D/E**（`ontoexec/app.fg_api`）；未配置时 `cognara-dev` 仍会起本机 `mockae` 夹具作对照。配置模型后，已接入 WeKnora ReAct Agent 引擎与原协议客户端。原生产 Session 服务、SSO与数据库服务尚未完成整合。不能把导入源码等同于所有功能已经上线。

## 启动

要求 Go 1.26.0+、Node.js 24、npm、Python 3（仅用于开发导入脚本）、git。首次需联网获取固定提交，先运行`make bootstrap`；源码展开到功能目录，已有产品文件不会被覆盖。**推荐（真实 D/E）** — 三个终端，先导出同一服务令牌：

```bash
export COGNARA_SERVICE_TOKEN=$(openssl rand -hex 16)
export DE_FG_URL=http://127.0.0.1:8080
make dev-de        # :8033  fg_api
make dev-api-de    # :8080  F/G，--cognitive-url → D/E
make dev-ui        # :5173
```

**仅 F/G + Mock 对照**（无 Python）：

```bash
make dev-api
make dev-ui
```

访问 `http://127.0.0.1:5173`。API 与 D/E 均只监听本机。API 启动必须显式提供 `--demo`；不要用于生产或向公网暴露。一键烟测：`make fg-de-smoke`。

登录页选择普通用户、应用开发者、管理员或隔离验证账户。选择普通用户 → 渠道补货助手 → 进入应用 → 提问“SO1002需求增加到350后，有多少物料缺口？” → 查看依据与来源。

验证时点为 **2026-04-02**，目标350、成品可用20、待产330、芯片需求336.6、当前可用60、原始缺口276.6。未纳入替代料和后续到货，不构成交期承诺。来源可用量可能含在途，不代表当天实物库存。

`--cognitive-url` 指向 D/E `fg_api` 基址（如 `http://127.0.0.1:8033`），并与 `COGNARA_SERVICE_TOKEN`、`DE_FG_URL` 配对；此时不启动本地 Mock。D/E 必须能回调 Go 内部身份/授权端点。这个开关只替换业务适配，浏览器身份仍为本地验证账户，不能据此用于生产。详见 [FG_INTEGRATION.md](ontoexec/FG_INTEGRATION.md)。

开发数据保存在 `backend/platform/.devdata/state.json`；仅适用于单进程开发。不要放入真实客户数据或凭据。

## 目录

```text
frontend/src/cognara/          当前产品入口、页面、主题、请求与权限导航
frontend/src/components/       导入的通用UI组件
frontend/src/views/             上游页面移植参考；不直接开放为产品路由
backend/platform/cmd/cognara-dev/ 本机契约验证主程序
backend/platform/cmd/server/    导入的上游生产主程序；本轮未完成接线
backend/platform/internal/platform/
  applications/                草稿、发布快照、会话与本地事务存储
  api/                         前后端API、内部身份/授权/事件入口
  governance/                  本地身份、短期签名委托
  connectors/cognitive/        认知服务HTTP适配器
  mockae/                      不可用A–E的独立HTTP验证适配器
contracts/api/fg-ae-v0.3.json    当前18项内部接口契约
contracts/examples/            契约样例
scripts/                       真实HTTP契约验证
```

## 验证

```bash
make check
python -m pip install 'jsonschema[format-nongpl]==4.26.0'
COGNARA_CONTRACT_CAPTURE=/tmp/cognara-contract.jsonl go test -C backend/platform -count=1 ./internal/platform/api
python scripts/validate-contract-capture.py /tmp/cognara-contract.jsonl
```

`make check`检查本次新增模块和当前前端入口；不代表整个上游测试套件或原主服务集成均通过。详见 [开发状态](docs/development/implementation-status.md) 和 [来源与复用记录](docs/provenance/upstream.md)。

上游参考文件不重复提交，`.gitignore`只跟踪产品扩展与固定依赖清单。若需要修改导入文件，应显式使用`git add -f 路径`将该文件纳入版本管理，并在来源记录中说明补丁。不要仅修改未跟踪的参考文件。

## 第二轮：模型引擎与 SQLite

已接入固定版本 WeKnora `AgentEngine` / `ToolRegistry` / OpenAI-compatible Chat Completions 客户端；不是另写一个模型循环。只注册当前发布允许的受控服务工具，不开放系统命令、任意URL、SQL或Python沙箱。

模型配置示例见 `docs/development/models.example.json`。复制后填写自己的网关地址与模型名，密钥只设置在该配置引用的环境变量中；不要把密钥写进 JSON 或提交仓库。启动示例：

```bash
cd backend/platform
go run ./cmd/cognara-dev --demo --model-config ../../docs/development/models.local.json
```

模型配置页可查看注册状态及测试连接。随后在应用配置中选择主模型、保存并重新发布。未配置时继续使用 `validation-only`。测试连接会发起一次真实模型请求；协议自动化测试使用本地模型响应夹具，不消耗外部模型额度。当前没有真实提供方凭据，尚未完成商业模型服务实测。

可选 SQLite 存储（原 JSON 默认不变）：

```bash
cd backend/platform
go run ./cmd/cognara-dev --demo --storage sqlite --data .devdata/state.db
```

SQLite 使用 WAL、即时事务与每次读取重新加载状态，支持独立连接间的授权/配置可见性及事务回滚。这是本地持久化适配，不代表 PostgreSQL、多租户生产身份或多节点部署已经完成。切换存储不会自动迁移原 JSON 文件；请保留旧文件并显式选择原适配器读取旧数据。

受限内存环境的竞态检查采用 `-tags=nomsgpack -p 1`，关闭当前 JSON API 不使用的 Gin MessagePack 编解码，减少编译峰值内存。

SQLite 适配需启用 CGO 并安装 C 编译器；默认 JSON 适配不依赖 SQLite 服务。完整验证记录见 [第二轮测试记录](docs/development/test-report-v0.2.md)。

## 第三轮：受控资产与正式指标

原ReAct引擎按应用发布配置注册四种受控工具：资产发现、上下文读取、正式指标执行及服务调用。发现结果同时受发布引用与当前授权限制；上下文凭据不提供给模型。正式指标执行由服务端获取 `EXECUTION_CONTEXT`，再使用绑定身份、应用、发布、轮次及当前版本的凭据发起调用。

当前指标验证集实现 `chip-gap-metric` 的 `BASIC_METRIC`，结果与补货场景同口径；不支持任意SQL、用户指定版本、URL或未实现规则。现有数据不会自动扩大授权：要在既有应用中启用指标，管理员需显式授予该指标的 `asset.context.read` 和 `execution.invoke`，开发者选择资产与“正式指标执行”后重新发布。新验证数据库已提供这两条独立授权。

指标证据按指标权限重新鉴权，不需要额外授予场景服务调用权。消息保存事务内再次检查应用与本轮所用资源的授权。业务执行记录仍由A–E负责；Mock的上下文/幂等/执行记录只保存在当前进程内，不能代表跨重启恢复保证。

## 第四轮：历史恢复、请求追踪与异常管理

已完成助手消息可从 JSON/SQLite 中重建终止消息流；恢复不会调用模型或重做业务执行。历史读取、会话详情、重放及发送给模型的历史上下文统一应用当前资源授权，撤权内容会显示“访问受限”。新消息保存实际使用的资源与权限配置版本；旧消息按执行来源/原发布保守鉴权，未知配置版本不直接展示内容。

错误响应返回的请求编号与响应头一致，可在管理员异常管理中定位。异常支持确认、标记解决和重新打开，并使用版本号避免覆盖他人的处理。异常状态变更不会自动重试业务执行；错误正文不透传提供方原始诊断、密钥或SQL详情。

事件接收校验v0.3审计/用量字段；事件、去重凭据在同一次持久化更新中写入，补投可返回DUPLICATE而不重复入账。授权变更和发布也与对应审计记录同事务写入。审计、用量和异常均按企业隔离。

恢复保证仅覆盖已经持久化完成的消息。进行中执行恢复、A–E发送方发件箱、生产身份与分布式部署仍待整合。A–E原始证据由业务服务负责保存；Mock重启后仍可能无法读取旧执行证据。

接口校验需要日期时间格式依赖；校验器在缺少该依赖时会直接失败，避免静默跳过。对话输入上限按4000个Unicode码点检查，中文按字符计数。

## 第五轮：PostgreSQL 与程序启动验证

已增加可选 PostgreSQL 适配，复用仓库已有 pgx 驱动。连接串只从服务端环境变量读取，默认变量名为 `COGNARA_POSTGRES_DSN`，可用 `--postgres-dsn-env`选择变量名。启动命令：

```bash
cd backend/platform
go run ./cmd/cognara-dev --demo --storage postgres
```

应用需要在目标schema创建/读写`cognara_fg_state`表；启动迁移串行化，已有状态不重新播种。更新使用事务和行锁；取消和超时传递到数据库。`GET /health`用于进程存活检查，`GET /ready`检查持久化状态可读且版本受支持，失败返回503；两者不代表所有外部模型与A–E服务都健康。

当前 PostgreSQL 表使用JSONB保存现有聚合状态，以保持接口与旧数据结构兼容。这是事务与连接的验证适配，不是最终归一化生产表设计、数据库RLS或分布式部署方案。仍使用本地验证身份，需要显式`--demo`。

### 真实数据库与启动测试

将`COGNARA_TEST_POSTGRES_DSN`设为专用测试数据库的postgres URL后：

```bash
make check-postgres
make verify-postgres
```

数据库集成测试创建并清理独立临时schema；程序启动验证会在专用测试库中保存验证应用与消息。不要将测试变量指向业务数据库。GitHub Actions使用独立PostgreSQL 15服务，并强制要求真实数据库测试，避免未配置时静默跳过。

`make verify-runtime`会编译开发程序，并验证JSON和SQLite模式的启动、业务调用、退出、重启及重放。三个模式均已进行真实进程验证，记录见[第五轮测试报告](docs/development/test-report-v0.5.md)。


## MySQL过渡验证模式

F/G生产目标为MySQL。当前新增适配仍把验证状态存于InnoDB的单行JSON列，保持事务语义用于迁移前验证，不是生产表模型。仅用于独立验证库，不导入真实业务数据。设置服务环境变量COGNARA_MYSQL_DSN（Go MySQL驱动DSN格式，由部署环境注入，不提交秘密）后运行：

```bash
cd backend/platform
go run ./cmd/cognara-dev --demo --storage mysql
```

库须预先创建；适配仅初始化cognara_fg_state，不自动搬迁其他存储数据。--mysql-dsn-env可指定其他环境变量名。真实集成测试另用COGNARA_TEST_MYSQL_DSN，测试账户须能创建/删除随机cognara_test_*独立测试库；生产账号不需要此测试权限。CI强制MySQL 8.4测试，并保留PostgreSQL历史回归。

### 迁移前只读快照

在已有MySQL验证库上设置COGNARA_MYSQL_DSN后，可执行：

```bash
cd backend/platform
go run ./cmd/cognara-state-export --output /secure-backups/fg-state.json
```

父目录须已存在；目标文件须不存在。命令不初始化、不写源库，输出仅含SHA-256、大小和记录数量。文件保留完整状态及未知字段，权限0600，含业务数据，请勿提交Git。此工具仅导出过渡聚合状态，不是生产物理备份或恢复工具；详细边界见[第十八轮记录](docs/development/test-report-v0.18.md)。

### 导入到空MySQL目标

停止目标验证应用，预先创建独立空库，通过COGNARA_MYSQL_DSN指向该目标库。将导出报告中的摘要赋给SNAPSHOT_SHA256环境变量，再显式导入：

```bash
cd backend/platform
go run ./cmd/cognara-state-import --input /secure-backups/fg-state.json --expected-sha256 "$SNAPSHOT_SHA256" --source-schema-version 1
```

不要先运行普通开发宿主初始化目标，已有种子状态也会导致导入拒绝。工具不覆盖已有记录，不修改源文件；失败可能留下空表，提交状态不明时先检查目标。导入只覆盖过渡聚合状态，不恢复外部A–E证据；正式生产表迁移仍待完成。详情见[第十九轮记录](docs/development/test-report-v0.19.md)。

### 审计关系表迁移（显式、可选）

停止目标应用，先导出并核对v1快照，同时保留独立数据库备份，再在副本测试：

```bash
cd backend/platform
go run ./cmd/cognara-migrate-audit --apply
```

连接仍取COGNARA_MYSQL_DSN。工具将审计与状态版本同事务迁至v2；本版本程序支持v1/v2，旧程序不兼容v2。失败可能留下空审计表，不自动删表。**新工具已支持v1/v2逻辑快照，旧版v1专用工具仍拒绝v2；生产仍须保留完整数据库备份。** 回滚需要停机恢复迁移前数据库和匹配程序。该阶段仍保留聚合状态锁，详见[第二十轮记录](docs/development/test-report-v0.20.md)。


### v2逻辑快照与恢复

审计拆表后，导出命令自动识别v2，在同一只读事务中导出业务状态及审计记录，报告增加source_schema_version和audit_events。v1仍输出原JSON，v2输出带format/schema_version/state/audit的封套。依据导出报告恢复到独立空库：

```bash
cd backend/platform
go run ./cmd/cognara-state-import --input /secure-backups/fg-v2.json --expected-sha256 "$SNAPSHOT_SHA256" --source-schema-version 2
```

新目标不能已有状态或审计记录；两个部分同事务提交，不覆盖、不合并旧数据。先在副本核对、试运行，再手动切换连接；快照不恢复外部A–E证据，也不替代物理备份、binlog或时间点恢复。详见[第二十三轮记录](docs/development/test-report-v0.23.md)。

恢复验收已纳入CI：在独立MySQL源库运行真实编译宿主，通过HTTP产生业务结果，再由导出/导入命令恢复至新库，验证历史回放不重复计费、新Turn可调用、撤权脱敏和审计继续追加。范围与边界见[第二十四轮记录](docs/development/test-report-v0.24.md)。

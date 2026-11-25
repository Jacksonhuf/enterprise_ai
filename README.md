# 企业认知与认知服务平台

## 1. 项目简介

本项目建设企业认知与认知服务平台。

平台以统一业务语义和企业认知资产为基础，将企业业务知识、数据、业务规则、分析与决策逻辑组织为可统一管理、可查找复用、可计算执行、可追溯解释的认知资产及认知服务。

平台面向企业内部业务应用、平台自有认知应用和外部 AI 应用/Agent
提供可信的业务认知基础能力。

## 2. 当前设计基线

本项目已完成三个阶段的主要方案设计：

-   第一阶段：平台定位与业务能力蓝图。
-   第二阶段：产品功能与交互设计。
-   第三阶段：总体技术架构及工程设计。

当前有效设计文件以 `docs/00_current_project_baseline_index.md` 为入口。

未经确认的 `OPEN`、`CANDIDATE`、`PROPOSED`、`DEFERRED`
事项不得自动视为正式设计。

## 3. 总体技术架构

平台目标架构：

-   Python 模块化单体，A 至 G 为逻辑业务模块。
-   前端和后端独立工程。
-   MySQL 承担平台元数据及模拟业务事实数据，逻辑隔离。
-   Neo4j 选择性持久化核心业务实体和关系。
-   Ontop 提供关系型数据语义虚拟访问能力，由 C2 管理。
-   RDFLib、Semantica、PySHACL 按需提供语义模型处理能力。
-   Docker Compose 用于 MVP 阶段的组件部署。

以上为目标架构，不代表相关业务模块和第三方组件集成均已完成。当前已建立
FastAPI 最小应用、基础配置、日志配置及 MySQL
基础连接；Semantica、Neo4j、Ontop
等组件仍需按具体开发任务开展集成验证和真实组件 PoC。

第三方组件版本、具体 API、部分数据 Schema
和性能参数仍需验证，不得将候选方案视为已冻结选型。

## 4. 核心业务模块

  模块   职责
  ------ ----------------------------
  A      统一认知资产管理
  B      企业业务认知资产定义与管理
  C      认知数据与知识资源管理
  D      认知执行与计算
  E      认知服务管理与开放
  F      认知应用构建与运行
  G      认知治理、安全与平台运营

各模块在同一个 Python 后端中保持独立职责、数据写入权威和模块接口。

## 5. 项目目录

-   `backend/`：Python 后端代码及测试。
-   `frontend/`：独立前端工程。
-   `contracts/`：跨模块及前后端 API、数据契约。
-   `scripts/`：数据准备、PoC 和开发辅助脚本。
-   `docs/`：正式业务、产品、架构和工程设计文档。
-   `deployment/`：Docker 及环境部署配置。
-   `AGENTS.md`：Codex 项目级开发指令。

后端 Python 源码位于 `backend/src/cognitive_platform/`，测试位于
`backend/tests/`。

## 6. 数据与安全原则

-   平台元数据与模拟业务事实数据逻辑隔离。
-   各模块拥有自己的数据写入权威。
-   不允许跨模块直接访问其他模块的 Repository、ORM 或数据库表。
-   B1 原始 TTL 模型包是业务语义模型权威。
-   A5 是 Mapping 业务配置权威，C2 负责派生 Ontop 运行配置。
-   Neo4j 只保存有必要持久化的核心实体和关系。
-   身份、权限和实际数据访问范围必须在运行时校验。
-   密码、Token 及其他秘密不得进入 Git 和普通日志。

## 7. 开发规范

开发任务必须具备明确的目标、设计依据、模块边界、依赖、接口契约、验收标准和测试要求。

Codex 应先理解设计文档和现有代码，再制定实现计划。

不得擅自修改已确认的业务规则、产品交互和总体架构。

后端开发以 `backend/`
为主要修改范围。前端由独立开发工作承担；涉及前后端接口时，应同步维护
`contracts/` 中经任务授权的接口契约。

详细规则见根目录 `AGENTS.md`。

## 8. 开发环境及启动

### 8.1 当前已验证的本地环境

-   Python：3.13.8。
-   虚拟环境：项目根目录 `.venv/`。
-   依赖清单：根目录 `requirements.txt`。
-   MySQL：本地已验证连接的服务器版本为 8.4.11。

Python
版本是当前本地已验证版本；是否作为项目统一强制版本，后续可在工程规范中明确。

### 8.2 初始化 Python 环境

在项目根目录打开 PowerShell，激活项目虚拟环境：

``` powershell
.\.venv\Scripts\Activate.ps1
```

安装项目依赖：

``` powershell
python -m pip install -r .\requirements.txt
```

检查依赖：

``` powershell
python -m pip check
```

### 8.3 本地环境配置

首次配置时，复制环境变量模板：

``` powershell
if (-not (Test-Path .\.env)) { Copy-Item .\.env.example .\.env }
```

编辑项目根目录 `.env`，填写本地 MySQL 连接信息：

-   `MYSQL_HOST`
-   `MYSQL_PORT`
-   `MYSQL_DATABASE`
-   `MYSQL_USER`
-   `MYSQL_PASSWORD`

`.env` 仅用于本地开发，不得提交到 Git。`.env.example`
只保留变量名称和非敏感默认值，不得填写真实密码、Token 或其他秘密。

当前 MySQL 基础连接通过 `mysql-connector-python`
实现。目标数据库应预先存在；本项目当前没有在应用启动时自动创建数据库或执行数据库迁移的机制。

### 8.4 启动后端

在项目根目录执行：

``` powershell
python -m uvicorn cognitive_platform.main:app --app-dir .\backend\src --host 127.0.0.1 --port 8000
```

健康检查：

``` powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

预期返回：

``` json
{"status":"ok"}
```

交互式 API 文档地址：

``` text
http://127.0.0.1:8000/docs
```

### 8.5 日志

当前基础日志配置位于
`backend/src/cognitive_platform/logging_config.py`。业务代码应使用统一日志配置，不得记录密码、Token、连接凭据或其他敏感信息。

## 9. 测试与技术验证

### 9.1 设置 Python 模块路径

在项目根目录的 PowerShell 中执行：

``` powershell
$env:PYTHONPATH = (Resolve-Path .\backend\src).Path
```

### 9.2 运行单元测试

``` powershell
python -m pytest .\backend\tests\unit -v
```

### 9.3 运行 MySQL 集成测试

确保 MySQL 服务运行、目标数据库已存在，并且 `.env`
中的连接信息正确，然后执行：

``` powershell
python -m pytest .\backend\tests\integration -v
```

### 9.4 运行全部测试

``` powershell
python -m pytest .\backend\tests -v
```

全部测试包含真实 MySQL 连接集成测试，因此需要满足上述 MySQL 环境条件。

### 9.5 其他基础检查

检查依赖：

``` powershell
python -m pip check
```

检查后端源码语法：

``` powershell
python -m compileall .\backend\src -q
```

测试替身或单元测试通过不代表真实组件 PoC 通过。Semantica、Neo4j、Ontop
等组件的集成验证应分别记录组件版本、测试数据、实际结果、异常场景和遗留问题。

## 10. 当前开发范围

当前拟优先开展 A、B、C 三个能力域的后端工程建设。

具体开发任务和实施顺序以 `docs/development/`
中经确认的开发计划和任务文件为准。

A 至 G 的总体业务职责和边界保持不变。当前已有的最小后端工程基础不代表 A
至 G 业务功能已经实现。

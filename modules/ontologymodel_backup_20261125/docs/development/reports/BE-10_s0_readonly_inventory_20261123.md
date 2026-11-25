# BE-10 S0 现场核验

2026-11-23，北京时间。S0 为只读检查，完成后进入已授权的离线开发。

- `master` 跟踪 `origin/master`，HEAD 为 `6cb8a7e90a7aef839b94361312322dcb0b4298ec`，暂存区为空。既有 `main.py` 有 2 行 BE-09 修改。未跟踪文件为 3 个 A4 源文件、2 个 A4 测试、A4 契约、BE-09 与 BE-10 两份任务书、5 份 BE-09 报告。任务书与这些既有文件均属于工作区输入。
- 后端已有 A、B、C 和 BE-02 安全执行层；C 域已有 C1 Service、Model 与 MySQL Adapter。C2 位于目标域但尚无模块实现。未发现 D2/D3、G1 正式范围、G2 审计交付或 `deployment/` 中的 Ontop 配置。现有契约放在 `contracts/`，测试在 `backend/tests/{unit,contract,integration}`，显式迁移在 `scripts/migrations/`。
- A5 公开 `get(evidence, id, revision=None)` 与 `derivation_input(evidence, id, revision=...)`，绑定 B1 确切包、C1 结构与摘要，返回静态通过的候选修订。任务要求的正式修订可用状态、撤销及显式确认需要 A5 提供方。B1 的 `read_package(evidence, key)` 和 B1/A6 公共 `read_approval(evidence, key)` 提供确切包及审核证据。A6 `get_lifecycle` 支持当前正式状态读取；`resolve_effective` 需要已注册的消费者兼容性。C1 `get_source`、`get_resource` 提供精确修订及连接元数据，缺独立可用性/撤销证明。
- A4 和 BE-08 有只读证明需求，BE-08 另有固定查询及确切配置消费契约。BE-09 五份报告、BE-08 S1/S2、BE-08 消费契约及 A4 契约已核对。未找到任务启动时晚于上述 S2 的 BE-08 专项报告。BE-08 历史隔离 MySQL 证据使用合成配置执行提供方。BE-09 历史报告中真实 G1 未交付，A4 执行上下文部分完成。
- `C:/ontop/lib` 含 5.5.0 的 CLI、Endpoint 和 Endpoint Core，`C:/ontop/jdbc` 含 Connector/J 26.10.0；本机识别到 Temurin 17 和 Docker 命令。BE-05 历史报告记录两组 5.5.0 CLI 组件验证。现场未运行 CLI、探测 Endpoint、调用 Docker daemon 或访问数据库。官方发布、Apache 2.0、原生 OBDA 与 Endpoint 见 [Ontop 文档](https://ontop-vkg.org/guide/) 和 [CLI](https://ontop-vkg.org/guide/cli)。
- 使用既有 `.venv` Python 3.13.8 与 `requirements.txt`。离线测试需禁用 dotenv、独立 MySQL 开关和外部 pytest 插件，排除无门禁的基础真库测试。BE-05 的派生脚本是固定数据 PoC，可复用映射转换规则与预期，不把 A/B 固定表、模型摘要和诊断 SQL 搬进运行服务。

## 实施范围

新增 `backend/src/cognitive_platform/domains/c_resources/c2_*.py`、BE-10 自有测试、`contracts/BE-10_*.md`、`scripts/migrations/c2/`、`scripts/poc/be10/` 与任务报告。C2 只写入派生配置及状态。复用公开上游入口，缺失能力以待确认 Port 表达。运行服务绑定不可变 Ontop 实例，显式激活只切换 C2 配置引用。先以合成数据验证确定性和失败关闭，再按门禁执行真实组件及联合验收。技术参数与查询支持矩阵保持候选。

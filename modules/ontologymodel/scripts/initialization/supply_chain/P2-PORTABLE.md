# P2 2.0.0 · 跨机输入与空库验证

此包是 #486 的第一阶段交付。只含可移植输入、离线检查和一次性空库验证。不能启动常驻的完整平台，不包含用户、授权回执、模型密钥或已激活的 C2。不得指向共享库。不要用旧机的 local_v2、local_p2_copy 替代目标机安装。

## 目标机复验

在解压目录运行。需要 Python 3.11 或更高版本。仅核对文件时不需要 Docker、原仓库、原用户目录、网络或项目虚拟环境。先向交付方核对压缩包摘要，再运行可信代码。内部 checksums.json 只检测变动。

```text
python -I -B p2_portable.py verify
python -B p2_portable.py smoke both
```

第二条仅供已获准创建临时容器的独立开发机。Docker 必须指向本机 Linux 引擎，并已备好 mysql:8.4.13 和 neo4j:5 镜像。可将 both 换成 mysql 或 neo4j。命令禁止拉取，禁止网络，无映射端口，不使用主机现有数据库或目录。只向新容器写入。MySQL 按 25 个迁移文件建立元数据表，分别导入并逐表核数，重跑保护应拒绝非空库。Neo4j 加载约束、42 组事务语句并按投影摘要回查节点和关系数。结束时只停止本次新建的容器，由 Docker 自动销毁容器及其匿名卷。强制中断后按本次日志里的完整容器名核实残留，禁止清理其他容器或卷。

成功输出应包含 source 33 582、facts 16 383、metadata 35、graph 199 311。每次 smoke 都是新空库。它不证明正式业务接口可用或重启后能恢复数据。

## 两种输入

- basic 含原始 32 项业务资产输入。适合手册 02 从零编制，不携带四项扩展或 F 应用。
- full 在相同基础上含 handbook_extensions.json 及 fg 目录。按术语、指标、规则、经验顺序解析目标版本并独立审核。核对 36 项目录、35 项应用引用、16 个执行授权和 5 个工具。部分指标还需审核单厂窗口，不能只凭同名选择多厂定义。plan.json 中的清单仅为期望范围，不直接授予权限。
- 在目标机将已审核的代号与目标 asset_id 逐一对应，保存为 UTF-8 JSON 对象 bindings.json。键名见 plan.json 的 application.read，值为目标资产 ID 字符串。不可按名称猜选。文件与下面输出均放在解压目录外。请在 full 目录执行。

```text
python -I -B fg/resolve_app.py ../bindings.json ../draft.json --prepare
python -I -B fg/resolve_app.py ../bindings.json ../published.json
```

第一步生成应用配置草稿，拒绝覆盖，不写平台。审核模型别名、欢迎语、合成提示词、引用和工具后，通过目标 F 管理服务配置和发布。第二步比对实际发布导出的配置对象，不包含外层发布元数据。草稿不等同于发布快照。需要单独查验目标版本、模型凭据、厂别和执行授权。测试题只用于验证，不参与运行选资产。

## 正式安装仍需的步骤

1. 目标机签发独立开发身份、审核和最小权限。四个 C1 逻辑来源由 plan.json 列出。目标机解析凭据引用，原始 ERP 业务表和图投影上游来源分开。候选不能直接视为已登记。
2. 由 A5 审核三项关系映射和 28 个图映射。C2 仅从已发布的三项关系映射派生配置，按目标机只读身份做候选验证、激活和回退。逐组记录实例、映射修订、运行状态和到期时间。停用前确认使用者，重启后核验指纹、版本、授权期限和只读查询。过期重新审核，不能从原机复制运行文件。
3. 目标机需正式 B1、工作台、审核、F/G 与 D/E 宿主。基础模式验证四项未预装，再按手册页面编制。完整模式验证扩展及目标应用发布，普通用户从原版页面查询，核对同轮证据、审计和跨厂拒绝，再重启复核。没有这些记录时标记 NOT_RUN。

## 从源码生成

在项目根目录运行下列命令，导出目录使用新的独立路径。将 basic 替换成 full 可生成完整联调输入包。复用完全相同的输出目录仅校验，不覆盖已修改内容。普通平台启动不调用本脚本。

```text
python -I -B modules/ontologymodel/scripts/initialization/supply_chain/p2_portable.py preflight basic
python -I -B modules/ontologymodel/scripts/initialization/supply_chain/p2_portable.py prepare basic <新目录>
```

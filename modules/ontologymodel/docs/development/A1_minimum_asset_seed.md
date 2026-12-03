# A1 最小资产种子工具

## 目的与边界

`scripts/seeds/a1_minimum.py` 为一个已审核 B1 模型建立最小可用链路：

`B1 模型登记 -> TTL 包导入 -> B1 专业审核 -> A1 资产绑定 -> A6 生效`

工具只调用 `B1Service`、`AssetService`、`LifecycleService` 和
`B1LifecycleAdapter`。它不直接写模块表、不执行 DDL、不创建通用 ETL，也不把
A1 身份或 A6 生效状态伪装成专业审核。B2/B3、C1/A5/C2 和真实图数据不在本工具范围内。

固定输入为
`backend/resources/ontology/B1_supply_chain_ontology_v1.1.ttl`，仓库内容
SHA-256 为
`e30820ae5e85dcee6ad8dde04e4fc955635ca27badd8612b1a1653af74c33cb3`。
Windows 检出的 CRLF 会先归一为仓库中的 LF 再校验和导入，避免同一内容因宿主换行策略产生不同摘要。

## 权限动作与接口

工具创建一次性的本地 G1 授权边界，使用固定的 User/Application 双身份。命令行输入不能扩大动作、资源或范围。

| 模块接口 | 允许动作 | 最大范围 |
|---|---|---|
| `B1Service.register/catalog` | `b1.register`、`b1.read` | 所选模型 |
| `B1Service.import_package/read_package` | `b1.import`、`b1.read` | 所选版本 |
| `B1Service.record_review` | `b1.review` | 所选版本 |
| `AssetService.register_asset/find_by_professional_ref` | `a1.register`、`a1.read`、`a3.assign` | 所选专业引用和配置 Owner |
| `AssetService.get_asset`、`LifecycleService` 绑定校验 | `a123.read` | 已解析的资产 ID |
| `LifecycleService.activate/get_lifecycle` | `a6.activate`、`a6.read` | 资产 ID 与所选专业版本 |

审核适配器只允许所选模型、版本、实际 B1 包摘要及显式
`--approval-evidence-ref` 对应的审核声明。缺少可信声明时 A6 不生效。

## 使用

凭据只从环境变量读取，不提供密码命令行参数：

```powershell
$env:MYSQL_HOST = "<host>"
$env:MYSQL_PORT = "3306"
$env:MYSQL_DATABASE = "<platform-database>"
$env:MYSQL_USER = "<seed-account>"
$env:MYSQL_PASSWORD = "<from-secret-store>"
$env:PYTHONPATH = "<module-root>;<module-root>/backend/src"

python scripts/seeds/a1_minimum.py --check `
  --approval-evidence-ref "<approved-change-or-review-record>"
```

只读检查会验证 TTL 摘要、B1 模型/包/审核、A1 绑定和 A6 状态，并输出确定性的
后续动作。它不写数据库。使用以下命令执行：

```powershell
python scripts/seeds/a1_minimum.py --apply `
  --confirm-database "<the-same-MYSQL_DATABASE-value>" `
  --approval-evidence-ref "<approved-change-or-review-record>"
```

函数签名及参数：

| 参数 | 用途 |
|---|---|
| `--check` | 默认模式，只读检查 |
| `--apply` | 显式执行五个领域动作 |
| `--confirm-database` | `--apply` 必填，必须与连接库名完全一致 |
| `--approval-evidence-ref` | 必填的外部审批记录引用，不是凭据 |
| `--ttl`、`--ttl-sha256` | 非默认模型输入时必须同时显式提供 |
| `--domain`、`--model`、`--version`、`--label` | 模型包标识 |
| `--owner-kind`、`--owner` | A3 Owner，当前支持 `USER`/`GROUP` |
| `--operator`、`--application` | 一次性双身份主体 |

## 幂等与兼容

- 模型、包、审核、A1 绑定全部存在且内容一致时，重复 `--apply` 不追加记录。
- B1 包已存在但审核尚未记录时，只追加一次审核。
- A6 已为同一版本、包摘要和审核修订时返回成功；`INACTIVE`、其他版本、不同摘要或不同审核证据均失败关闭。
- A1 已存在但专业引用、名称、技术类型或 Owner 不匹配时失败关闭，不自动覆盖。
- B1 模型标签或包成员摘要不匹配时失败关闭，不尝试重导入覆盖。
- 跨 B1/A1/A6 的多个事务不能宣称原子。失败后可能保留已完成步骤；修正前置条件后可依据确定状态继续，工具不会回滚或删除既有记录。
- 当前工具面向单管理员串行执行；不要并发运行多个 `--apply`，以免在 B1 审核追加处竞争。
- 输出 JSON 只含库名、模型、版本、摘要、状态、动作和稳定错误码，不输出连接串、账号或密码。

## A4 可见性

自动化测试在 A6 生效后以 A4 公共接口验证：

- `discover` 返回该 A1 资产；
- `STANDARD` 上下文返回摘要以及 `package_version=1.1.0`、`activation_revision=1`；
- 专业摘要中的包摘要与 B1 读回一致。

真实环境的 A4 候选来源仍必须按宿主装配提供该资产 ID。本工具不改变 A4 的授权、搜索投影或 API 契约。

## 验证边界

单元测试使用真实领域服务与内存仓储，覆盖只读检查、完整执行、幂等、TTL 摘要不匹配、审批不可信、A1/B1 状态冲突、目标库确认以及输出脱敏。未执行真实 MySQL 写入、真实迁移、图加载、B2/B3 全量资产或生产 UAT；这些不能由本测试替代。

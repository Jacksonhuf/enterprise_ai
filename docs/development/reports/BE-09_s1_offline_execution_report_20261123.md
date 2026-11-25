# BE-09 S1 离线执行报告

2026-11-23（北京时间）。根据 BE-09 V1.1 的 G0/S0＋G1/S1 连续授权，完成 A4 只读应用服务、最小 REST、真实公开服务装配的离线测试和回归。分支 `master`，HEAD `6cb8a7e90a7aef839b94361312322dcb0b4298ec`。原未跟踪执行说明书保留。

## 实现及证据范围

- A4 使用 A123 的显式受权读取与 A6 当前事件。Discover 从受信范围提供方取得候选，独立校验 User 和委托端及逐资产读取，再应用分类、状态和 ID 锚点分页。范围提供方缺失时关闭目录读取。
- Context 复用 A123、A6、B1 catalog、确切包读取和现有 B1 审核适配，在返回前复核必需权限与版本。模型、资产、生命周期读写仍归原模块。Owner 字段单独授权，A4 只序列化白名单字段。
- 有界关联及证据读取通过窄接口。测试覆盖双方授权、可见性变化和裁剪。可选 BE-08 证明使用实际 `ExactCompatibility.proof_ref` 与合成注册表，已有证据 ID 使用已标记的合成受权读取方。缺证据入口时可降为 `NOT_READY`。REST 默认关闭，无缓存，应用入口仅新增挂载。
- 单元、契约、REST 离线集成运行使用实际 BE-02、A123、A6、B1 公开服务及 BE-08 精确证明查询。仓储、身份、策略、目录范围、A5 普通关系、审核时证明、证明注册表和证据读取均为离线替身。测试夹具中的活动权限、证据和模型包均为合成数据。

## 实际命令与结果

从仓库根运行现有 `.venv`。每次独立设置临时目录。禁用 dotenv、外部 pytest 插件和实库开关。原 `test_mysql_connection.py` 属直接真库测试，排除运行。未连接 MySQL、Ontop、Neo4j 或真实 G1。

```powershell
$env:PYTHONPATH='backend/src'
$env:PYTHON_DOTENV_DISABLED='1'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTEST_ADDOPTS=''
$env:PYTEST_PLUGINS=''
$env:BE09_MYSQL_L2='0'
$env:BE08_MYSQL_L2='0'
$env:BE07_MYSQL_L2='0'
$env:BE06_MYSQL_L2='0'
$env:A5_MYSQL_L2='0'
$env:B1_MYSQL_L2='0'
$env:C1_MYSQL_L2='0'
$be09Temp=Join-Path (Resolve-Path .venv) ('be09-offline-' + [guid]::NewGuid().ToString('N'))
```

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be09Temp backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_be09_a4_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be09Temp backend/tests/unit/test_access_control.py backend/tests/unit/test_security_context.py backend/tests/contract/test_security_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be09Temp backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py
.\.venv\Scripts\python.exe -B -m pytest -q -rs -p no:cacheprovider --tb=short --basetemp $be09Temp backend/tests/unit backend/tests/contract backend/tests/integration/test_be06_a123_mysql.py backend/tests/integration/test_a5_mysql.py backend/tests/integration/test_b1_mysql.py backend/tests/integration/test_c1_mysql.py scripts/data_prep/be04/tests
```

| 实际执行 | 退出码 | 通过 | 失败 | 跳过 |
|---|---:|---:|---:|---:|
| BE-09 首轮 | 0 | 49 | 0 | 0 |
| BE-09 范围、关联与证据追加负测 | 0 | 55 | 0 | 0 |
| BE-09 最终专项（含 REST 离线集成） | 0 | 58 | 0 | 0 |
| BE-02 安全 | 0 | 69 | 0 | 0 |
| BE-08 独立影响回归 | 0 | 60 | 0 | 0 |
| BE-01—09 受影响回归含 BE-04 数据准备测试 | 0 | 379 | 0 | 5 |

跳过为 A123、A5、C1 各 1 项和 B1 2 项真实 MySQL 测试。有 1 项既有 Starlette TestClient 与 httpx 的弃用警告。专项与全量结果有重叠。

## AC 分项

| 用例 | 结论 | 证据与缺口 |
|---|---|---|
| AC-01 Discover | PARTIAL | 合成受权范围结合真实 A123/A6，通过分类、治理/普通、稳定锚点及剔除无权 ID 后的分页。负测断言无权 ID 未传到 A1/A6 业务读取且页内容和锚点一致。真实范围提供方、真实观察延迟及超出 32 个授权候选的范围查询待交付。登记 C1 条件尚未齐备，验证不混入。 |
| AC-02 SUMMARY | PASSED（离线） | 验证级别权限、通用投影、A6 当前状态及版本、Owner 单独授权且无权限继承。隐藏 Owner 变化和展示权限撤销均安全裁剪。 |
| AC-03 STANDARD | PARTIAL | 真实 B1 公开服务、合成审核证明验证精确包、摘要、内容授权与否决/故障/漂移关闭。普通 A5 一跳关系仅通过替身验证，真实入口缺失。 |
| AC-04 EXECUTION_CONTEXT | PARTIAL | 真实 BE-08 精确验证结合合成依赖、注册表和证据读取。通过拒绝、未知、错配、撤销、证据裁剪和 `NOT_READY`。真实 BE-08 授权依赖与已存证据读取仍缺。 |
| AC-05 权限 | PASSED（离线） | 直接 User、委托 User＋Application/Agent、最小范围、Owner 无特权、发现与内容分离、无权和不存在相同 HTTP 404。真实 G1 不在此证据范围内。 |
| AC-06 版本 | PASSED（离线） | 真实 A6 公开服务停用与再次生效，B1 摘要、校验/审核变化、授权撤销、漂移和拒绝旧版本回退。 |
| AC-07 有界裁剪 | PASSED（离线） | 32 个候选、20 个结果/页、8 条关系、64 KiB JSON、2 KiB 查询、2 秒观察预算，验证超限、重复参数、直接投影、敏感错误裁剪。受信同步提供方的 I/O 时限与真实运行延迟待联调。 |
| AC-08 回归和契约 | PASSED（离线） | 命令和退出码如上。REST 级别、受权调用、防泄漏和默认未装配均有实际测试。 |

`BE09_OFFLINE=PARTIAL`。S0 已归档。S2/MySQL 授权待批，S3/真实 G1 待交付，S4 离线已执行。正式基线无需变更。后续范围、关系及证据入口以 [专项申请](BE-09_s2_db_approval_request_20261123.md) 和 [A4 契约](../../../contracts/BE-09_a4_discovery_context_contract.md) 为准。

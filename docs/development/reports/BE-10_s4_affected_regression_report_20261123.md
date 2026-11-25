# BE-10 S4 受影响回归

2026-11-23，北京时间。仓库根使用项目 Python 3.13.8。每次设置独立可写 `--basetemp`，环境包含 `PYTHONPATH=backend/src`、`PYTHONDONTWRITEBYTECODE=1`、`PYTHON_DOTENV_DISABLED=1`、`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`，BE-03/04/05/06、BE-10 真实 MySQL 开关均为 0。测试参数共同包含 `-q -p no:cacheprovider`。无门禁的基础真库连接测试另行排除。批准后的 BE-10 真库执行见 [S2](BE-10_s2_ontop_poc_report_20261123.md)。

| 验证 | 命令主体 | 退出码及结果 |
|---|---|---|
| 后端受影响离线回归 | `python -B -m pytest backend/tests --ignore=backend/tests/integration/test_mysql_connection.py` | 0，412 通过、0 失败、6 个门禁真库用例跳过。 |
| BE-02、BE-08、BE-09 集中复测 | `python -B -m pytest backend/tests/unit/test_security_context.py backend/tests/unit/test_access_control.py backend/tests/contract/test_security_contract.py backend/tests/unit/test_be08_integration.py backend/tests/contract/test_be08_integration_contract.py backend/tests/unit/test_be09_a4_service.py backend/tests/contract/test_be09_a4_contract.py` | 0，187 通过、0 失败、0 跳过。 |
| BE-10 与 BE-04 辅助脚本 | `python -B -m pytest backend/tests/unit/test_be10_c2_runtime.py backend/tests/contract/test_be10_c2_contract.py scripts/data_prep/be04/tests` | 0，69 通过，含 BE-10 51 项及 BE-04 辅助脚本 18 项。 |
| Python 语法和依赖 | `compile()` 编译后端源码、BE-10 测试及 PoC Python；`python -B -m pip check` | 0，45 个 Python 文件编译成功，依赖无冲突。 |
| Git 差异检查 | `git diff --check`、暂存区读取 | 0，暂存区为空。现有 `main.py` 有 Git 的 LF/CRLF 转换提示。 |

回归保留既有 Starlette TestClient 对 httpx 的弃用提示。BE-01—09 离线受影响用例共 379 项通过（后端 361，加 BE-04 脚本 18），5 项原有独立真库测试离线跳过。BE-10 后端 51 项通过，新增 1 项真库测试在离线回归跳过，并在专项环境单独通过。BE-08、BE-09 的真实跨域状态由对应专项报告维持。

`BE01_09_REGRESSION=PASSED`（离线）。`ABC_BACKEND_E2E=NOT_RUN`。真实联合接口进度见 [S3 交接](BE-10_s3_cross_module_integration_report_20261123.md)。

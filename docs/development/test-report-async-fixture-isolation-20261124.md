# 异步测试幂等存储隔离修复

日期：2026-11-24（北京时间）。基线：main@571a4e0605d86faa99149fb7948b6683798b9b93。
本地基线源码树b70ccc00f2dbc11e0db30e610e211394f27401b2与远端一致。

## 问题与修复

处理PR #184审查意见：
https://github.com/Jacksonhuf/enterprise_ai/pull/184#discussion_r4666198479

异步安全专项的plane夹具原先只替换config.DATA_DIR。
fg_idempotency通过from config import DATA_DIR按值导入路径，仍将合成执行写入
原数据目录；即使21项测试全部通过，也可能创建或改写开发者的幂等缓存。

夹具现在同时替换fg_idempotency.DATA_DIR为tmp_path，测试结束后由monkeypatch恢复。
不更改生产存储行为、HTTP接口或旧记录处理，不自动清空已有开发缓存。

## 隔离回归

新增test_fg_async_fixture_isolation.py，在独立Python进程里运行整个21项安全专项，
DE_DATA_DIR指向测试专用的“开发者目录”，不接触真实开发者数据。

| 初始状态 | 断言 |
|---|---|
| 缓存不存在 | 运行后目录仍为空，不新建fg_idempotency.json或其他文件 |
| 已有缓存 | 预置哨兵JSON，运行后逐字节相同，且无新增文件 |

两个用例在修复前均失败：分别发现新文件和缓存改写；修复后通过。
子进程覆盖同一测试模块的完整执行，避免仅检查路径变量而遗漏实际写入。
新回归已加入make check-de与GitHub Actions D/E步骤。

## 本地验证

`NO_PROXY=127.0.0.1,localhost PYTEST_ADDOPTS='-o addopts= -ra' make check-de FG_DE_CHECK_INTEGRATED_ORDERS=1`

| 验证项 | 结果 |
|---|---|
| 既有D/E门禁 | 40 passed，另9个subtests通过 |
| 异步安全与夹具隔离 | 23 passed（21+2） |
| 独立订单集成专项 | 7 passed |
| R02 D/E接口矩阵 | 通过 |
| git diff --check | 通过 |

顶层用例合计70项；两个隔离用例中的子进程重复运行不再计入该合计。
依赖仅产生pytest/Starlette弃用提示。本次没有声称真实SSO/C2/MySQL、全量Go/前端
回归或生产验收通过；远端CI结果以实际运行记录为准。

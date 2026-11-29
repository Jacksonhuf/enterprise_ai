# R02 跨平台校验与当前门禁状态报告

日期：2026-11-28（北京时间）

## 1. 任务范围

本轮承接 R02“页面与 API 验收矩阵”及 R18 抽页映射校验，只修改校验脚本的文本编码读取和交付证据。不修改前端、业务 API、数据库、DDL、依赖、身份协议或正式产品设计。

设计依据：

- `modules/ontologymodel/docs/02-product-design/02_platform_product_design_v1.1.md` 第 10、11 章。
- `modules/ontologymodel/docs/03-architecture/03_platform_technical_architecture_consolidated_v0.3.md` 第 2、3 章。
- `docs/development/remaining-work-and-delivery-plan.md` 的 R02、R18 状态与每轮测试要求。
- `modules/ontologymodel/docs/00_current_project_baseline_index.md` 指定的正式基线目录。

## 2. 问题与修复

Windows 默认编码为 GBK。以下校验入口读取 UTF-8 JSON、TypeScript 或服务端源码时未声明编码，导致包含中文的合法 fixture 在解码阶段失败：

- `scripts/validate-r02-page-api-acceptance-matrix.py`
- `scripts/validate-r18-spot-manifest-sync.py`
- `scripts/validate-r02-r18-shared-shell-exemptions.py`

修复为对所有相关 `Path.read_text` 显式指定 `encoding="utf-8"`。修改只影响读取方式，不改变矩阵内容、匹配规则、R18 slug、缺口登记或验收口径。

## 3. 实际验证

以下命令均在 Windows、`PYTHONUTF8=0` 下执行，证明通过不依赖进程默认 UTF-8 模式：

```powershell
$env:PYTHONUTF8='0'
python scripts/validate-r18-spot-manifest-sync.py
python scripts/validate-r02-r18-shared-shell-exemptions.py docs/development/fixtures/r02-r18-shared-shell-exemptions-v1.45.json
python scripts/validate-r02-page-api-acceptance-matrix.py docs/development/fixtures/r02-page-api-acceptance-matrix-v1.45.json
```

结果：

- R18 manifest：`OK`，41 个抽页 slug 与 smoke 清单一致。
- R02/R18 shared-shell：`OK`，3 个共享壳豁免均可解析。
- R02 matrix：`OK`，17 个设计条目、41 个 R18 slug 均完成映射。
- `python -m py_compile`：三个修改脚本通过。
- `docs/development/fixtures` 下 297 个 JSON fixture：全部可解析。
- `ontoexec` 与 `modules/ontologymodel` Python 源码：`compileall` 通过。
- `scripts/validate-r02-de-fg-api-matrix.py`：通过，provider=`de-fg-api`。

## 4. 未执行门禁

以下项目未在本机执行，不能登记为通过：

- Go 构建与竞态回归：本机 PATH 无可复用 Go 工具链。
- Python pytest：现有虚拟环境未安装 `pytest`，项目规范禁止擅自安装。
- 前端测试、类型检查和构建：`frontend/node_modules` 未安装。
- 真实 MySQL/PostgreSQL、迁移、双实例和备份恢复：未提供专用 DSN，且不得擅自启动或修改数据库。
- D/E contract capture 校验：没有由 Go 测试生成的 JSONL capture 文件。

远端 GitHub Actions 最近 10 次 `main` validation 均为 failure。当前 `main@7d018c7` 作业 `141002075471` 的元数据显示 `runner_id=0`、`runner_name` 为空且没有任何步骤，说明 runner 在启动前失败，而不是测试步骤失败。只有 runner 恢复后取得同一提交的完整 CI 结果，才能关闭完整门禁。

## 5. 进度结论

- R02：矩阵与 R18 交叉校验的本地跨平台执行缺口已修复；R02 仍不是“整项验收”，字段、Figma、真实模型/A–E 等缺口保持开放。
- R18：41 个抽页清单保持一致；视觉和交互签核仍未关闭。
- 一级任务：未关闭口径仍为 20 项。
- CI：基础设施阻塞，不能用本地脚本通过替代完整 Go/MySQL/前端/浏览器门禁。

## 6. 设计状态冲突

仓库开放 Issue #199“架构讨论”仍将“是否正式采用 F/G Go + A—E Python 双后端”列为待形成结论事项。现行开发计划与代码已按双后端协作运行，但该采用关系不能据实现现状升级为 `CONFIRMED`。

本轮只修复语言无关的校验脚本，不改变双后端边界，也不发起目录迁移或架构重构。后续涉及跨后端职责、事务边界或接口权威的变更，应先关闭 Issue #199 或取得对应正式设计确认。

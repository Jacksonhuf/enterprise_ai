# R18 抽页身份隔离专项（2026-11-29）

## 问题

`frontend/scripts-smoke.mjs` 只在抽页声明了 `identity` 时写入浏览器演示身份；后续未声明身份的抽页会继承前一个身份。截图 manifest 又把缺省值记录为 `demo-admin`，导致工程元数据与 PNG 实际内容不一致。

当前 41 个抽页中，18 个管理员页曾经未显式声明身份。已抽查 `governance-access`、`governance-access-groups`、`governance-access-roles`、`settings-tenant`、`governance-usage` 等 PNG，实际显示“应用开发者 + 当前无法访问此功能”，不能作为管理员页面视觉基线。

## 修复

- 39 个非公开抽页全部显式声明 `demo-admin`、`demo-engineer` 或 `demo-user`。
- 2 个公开登录抽页不声明身份，manifest 记录 `identity: null`。
- 每次非公开采集前强制删除旧身份并写入本抽页身份。
- 采集前 fail-fast：公开页不得带身份，非公开页必须是受支持且显式声明的身份。
- manifest 记录实际使用的身份，不再以 `demo-admin` 回填。
- `validate-r18-spot-manifest-sync.py` 新增表单声明与 manifest 身份逐项一致校验。

修复入口：

- [scripts-smoke.mjs](../../frontend/scripts-smoke.mjs)
- [manifest.json](../../frontend/r18-baselines/manifest.json)
- [validate-r18-spot-manifest-sync.py](../../scripts/validate-r18-spot-manifest-sync.py)

## 验证

| 检查 | 结果 |
|---|---|
| `node --check frontend/scripts-smoke.mjs` | 通过 |
| `python scripts/validate-r18-spot-manifest-sync.py` | 通过，41 抽页 |
| `python -m py_compile scripts/validate-r18-spot-manifest-sync.py` | 通过 |
| manifest 身份分布 | 18 admin、14 engineer、7 user、2 public/null |

## 未验证

- 当前 `frontend/node_modules` 不存在，无法运行 Playwright 重新采集 PNG。
- 当前缺少 Go 工具链和 `cognara-dev` 二进制，无法启动浏览器 smoke 全链。
- 已提交的管理员 PNG 仍是修复前的错误画面。本批只修复采集/门禁，不伪造视觉证据；后续具备运行环境时必须重新采集并执行 R18 像素门。

## 结论

R18 抽页身份继承缺陷已修复并加入离线门禁；R18 整项仍为开发中，管理员 PNG 重建与 Figma 逐页验收尚未完成。

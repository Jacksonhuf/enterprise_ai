# R02 页面矩阵 API 注册一致性门禁（2026-11-30）

## 问题

`validate-r02-page-api-acceptance-matrix.py` 此前只验证页面路由、视图文件和 R18
slug，没有验证 `primary_apis`。矩阵中因此存在：

- `GET/PUT`、`POST/DELETE` 多方法合写，无法按单方法比较；
- `POST .../restore-draft` 省略路径，且并不存在该恢复接口；
- `GET /api/v1/settings/public` 未在任何后端路由中注册；
- `POST /api/v1/sessions` 不存在，实际入口是应用下创建会话；
- 路径参数名不一致，如 `{id}` 与 Go 路由的 `{app_id}`。

## 实现

- 新增 Go `server.go` 路由注册解析；
- `primary_apis` 必须严格为 `METHOD /path`；
- 逐项比较方法和路径段；
- 参数段采用位置匹配，允许矩阵 `{id}` 对应 Go `{app_id}`；
- 通用路由 `/governance/{section}` 可覆盖 users/groups/clients/roles/audit/status/
  usage 等真实 section；
- 矩阵修正为实际页面使用的 API：
  - 历史恢复使用读取 releases + PUT 新草稿，不虚构 restore-draft；
  - 授权创建与撤销拆为 POST/DELETE；
  - 异常列表使用通用 governance section，状态更新使用专用 POST；
  - 会话创建使用 `POST /apps/{app_id}/sessions`。

## 验证

```text
python scripts/validate-r02-page-api-acceptance-matrix.py <matrix> PASS
  17 design entries / 50 R18 slugs / 24 unique APIs
python scripts/validate-r02-page-api-open-gap-registry.py <registry> PASS
python scripts/validate-r02-r18-doc-sync.py PASS
python scripts/validate-r18-spot-manifest-sync.py PASS
```

同时在**未设置 `PYTHONUTF8`** 的 Windows 控制台，按 CI 参数运行全部16条 R02 门禁，
全部通过。所有 R02 JSON/文档读取统一显式 `UTF-8`，结果输出改 ASCII `<->`，避免
校验通过后因 GBK 控制台打印箭头而返回非零。该批量执行还修正了 PAGE-001 drilldown
fixture 未包含新增 `apps-user` 的漂移。

## 边界

本门禁证明页面矩阵引用的路径/方法已在 Go 路由表登记，不证明每个 API 的真实MySQL、
真实身份、真实A–E或生产可用性。Figma人工签收、人工读屏和生产UAT仍开放，R02不关闭。

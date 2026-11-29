# FGX-18 有界资源投影（2026-11-30）

## 范围

在 F/G 的现有 `fg_api` 中补齐冻结契约
`GET /internal/v1/resources/{id}/content-projection`。这是可选 C1 薄门面，
只返回当前获权资源的有限文本预览，不引入 DocReader、上传、完整解析或原文件下载。

当前本地验证资源：

```text
inventory-policy → 库存管理制度
媒体类型 → text/plain
预览 → 有界制度摘录
来源定位 → section:3
脱敏说明 → []
```

## 安全与状态

- 强制服务身份 Bearer Token、委托 Token、调用用途和 `X-Request-ID`；
- 先经过 G1 `asset.context.read` 授权，拒绝或不可达时不返回正文；
- 未知资源返回 404 `ASSET_UNAVAILABLE`；
- 响应严格匹配 `ResourceProjectionResponse`，文本最多 32000 字符；
- FGX-11 的 `RESOURCE_PROJECTION` 能力改为可用，并明确它不代表生产 C1 集成；
- OpenAPI 实现状态更新为 `LOCAL_IMPLEMENTED_NOT_PRODUCTION_ACCEPTED`，
  绑定本地契约测试。

## 边界

- 这是受版本控制的本地 F/G 验证资源，不是真实 C1 内容源；
- 不证明多租户生产索引、完整文档解析、OCR、原文件下载或联合 UAT；
- 不从 D/E Mock 或源码残留读取未授权正文；
- 不改变任何 A–E 专业能力或现有业务路由。

## 验证

- 合法投影匹配冻结 Schema；
- 未知资源、无请求 ID、错误服务身份、G1 拒绝与回调不可达均失败关闭；
- 投影路径不调用 D Runtime；
- FGX 实现状态校验器确认路由与本地证据一致。

实际结果：

```text
FGX-18及相邻F/G契约pytest: 65 passed
FGX实现状态: 13 local routes / 5 non-local operations
unittest discovery: 419 tests / OK (skipped=3)
isolated scenario acceptance:
  metrics/rules 64/64
  four scenarios 49/49
  console 34/34
  demo 96/96
compileall: passed
new contract test ruff: passed
```

仓库全量`pytest`仍存在与本次无关的既有测试隔离错误（如`fg_cancel`测试夹具
访问不存在的`DATA_DIR`、旧执行用例未带强制`X-Request-ID`），因此不能作为本轮
整库通过证据；正式门禁继续使用上述定向pytest与仓库既有unittest discovery。

# R11 合同测试切换到 referencing.Registry（2026-11-30）

## 目的

11 个 F/G 合同测试各自通过已弃用的 `jsonschema.RefResolver` 解析 OpenAPI 内部
`$ref`。这会产生重复弃用告警，并可能在未来 jsonschema 升级时失效。本轮统一改为
`referencing.Registry`，不改变合同、运行时响应或接口。

## 实现

- 新增 `app/fg_contract_validation.contract_validator`：
  - 从完整 OpenAPI 组件编译指定 Schema；
  - 为完整合同建立内容摘要 `urn` 资源，保留其内部 `$ref`；
  - 尊重合同已有 `$id`，只在缺失时生成稳定摘要 ID；
  - 深拷贝规范，避免校验过程修改共享合同；
  - 统一装载 `FormatChecker`；
  - 未知 Schema 名称明确抛错。
- 资产上下文、取消、直接完成事件、直接执行、发现、证据、执行 lookup、运维状态、
  引用验证、请求错误信封和服务执行 lookup 共 11 个合同测试改用该入口；
- ExecutionRequest 漂移门禁也复用同一入口，避免测试和脚本两套解析语义。

## 验证

```text
affected contract tests                       79 passed
ontoexec full pytest                          729 collected, PASS
ExecutionRequest profile drift gate           PASS
py_compile                                    PASS
RefResolver references in test_fg_*.py        0
```

合同测试告警仅剩 Starlette TestClient/httpx 弃用；本轮不处理该框架迁移。

## 边界

这是测试/验证基础设施迁移，不改变公开 API、错误信封或生产存储行为。R11 的正式
`ExecutionRequest` 联合冻结及生产/联合 UAT 仍未完成。

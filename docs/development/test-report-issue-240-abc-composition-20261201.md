# Issue #240 A/B/C 显式组合入口报告（2026-12-01）

## 结论

采用 Issue 建议的方案 A：可信宿主构建 `AbcProviders`，并新增正式 HTTP
组合门面 `compose_api()`。

新增文件：

- `modules/ontologymodel/backend/src/cognitive_platform/composition.py`
- `modules/ontologymodel/backend/tests/contract/test_abc_composition.py`

## 组合契约

```python
providers = build_abc_providers(
    connections=...,
    identity_provider=...,
    policy_provider=...,
    discovery_scope=...,
    ...
)

app = compose_api(
    providers,
    TrustedHttpRuntime(
        a4_evidence=lambda request: verified_a4_evidence(request),
        verify_bearer=host_bearer_verifier,
        workbench=optional_local_workbench,
    ),
)
```

职责边界：

- 数据连接、身份、策略、数据范围、Ontop readiness 由可信宿主提供；
- A4 不解析浏览器用户字段，只接受宿主验证后的 evidence；
- ABC-VAL 只有显式传入 LocalWorkbench 才启用；
- 默认 `main:app` 不自动连 MySQL、不自动打开 A4/ABC-VAL；
- composition 不创建第二套 Runtime，也不重定义 D/E 调用契约。

## 验证

```text
python -m pytest -q \
  modules/ontologymodel/backend/tests/contract/test_abc_composition.py

3 passed
```

覆盖：

- health/A4/A1/B1/ABC-VAL 路由组合清单；
- 可信 A4 evidence 可完成资产发现和上下文；
- 未提供 evidence 时 A4 503；
- 未提供 workbench 时 ABC-VAL 503；
- 错误 runtime 类型被拒绝。

## 边界

本批使用 INT-02 offline providers，证明工厂和 HTTP 组合契约，不连接真实 MySQL、
Ontop、D/E 或真实身份。真实 A/B/C 环境仍需按 R15/R22 填实数据库、身份、策略、
Ontop 和联合 UAT；“默认主 app 自动开启”被有意保持关闭。

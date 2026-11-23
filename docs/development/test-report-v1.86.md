# 测试报告 v1.86 · R12-γ 不可达/超时 · R19 夹具与入参校验

日期：2026-11-23（UTC）

## 范围

- Go：`TestFGDECognitiveUnreachableBlocksReleaseAndChat`、`TestFGDECognitiveClientTimeout`、`TestFGDEUnknownOrderRejectedByService`、`TestFGDESO1002NoGapLowQuantity`
- D/E：`validate_service_arguments` 于 `POST /internal/v1/service-executions`
- Python：`test_fg_validation_fixtures.py`

## 本地

```bash
python3 -m pytest -q ontoexec/tests/test_fg_validation_fixtures.py
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 -run TestFGDE ./internal/platform/api
make check-de
```

## 结论

R12-γ 在 F/G 客户端不可达/超时可复现；非法订单在 D/E 契约层 400。`integrated` 与 outbox 仍待 v1.87。
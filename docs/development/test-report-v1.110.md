# Test report v1.110

## Scope

Delivery reconcile gaps open a stable governance exception.

## Command

```bash
COGNARA_REQUIRE_FG_DE_TESTS=1 go test -C backend/platform -count=1 \
  -run 'TestReconcileGapOpensGovernanceException|TestOutbox' ./internal/platform/api
```

## Result

`TestReconcileGapOpensGovernanceException` passes (peer receipt deleted → reconcile → OPEN exception `DELIVERY_RECEIPT_GAP`).
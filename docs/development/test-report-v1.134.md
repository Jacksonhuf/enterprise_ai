# 测试报告 v1.134

## Runbook

- `runbook-r21-dashboard-v1133-v165-linkage-registration-ledger-v1.134.json`
- `runbook-r21-dashboard-v1133-v165-linkage-rehearsal-gate-v1.134.json`
- 链 **V1134**（81 步）；**C81–C82**

## R19 integrated

- `fg-de-integrated-so1003-order-v1.134.json`

## 本地验证

```bash
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.134.json
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.134.json
python3 scripts/validate-fg-de-integrated-so1003-order.py docs/development/fixtures/fg-de-integrated-so1003-order-v1.134.json
python3 -m pytest -q ontoexec/tests/test_fg_validation_fixtures.py
```
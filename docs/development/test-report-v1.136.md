# 测试报告 v1.136

## Runbook V1136（87 步）

- `runbook-fg-validation-chain-budget-registration-ledger-v1.136.json`
- `runbook-fg-validation-chain-budget-rehearsal-gate-v1.136.json`
- C85–C86

## R19

- `fg-de-integrated-so1003-delivery-commit-probe-v1.136.json`
- `probe-fg-de-so1003-delivery-commit-readonly.py`

## 本地验证

```bash
python3 scripts/validate-fg-de-integrated-so1003-delivery-commit-probe.py docs/development/fixtures/fg-de-integrated-so1003-delivery-commit-probe-v1.136.json
python3 scripts/validate-runbook-fg-validation-chain-budget-registration-ledger.py docs/development/fixtures/runbook-fg-validation-chain-budget-registration-ledger-v1.136.json
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.136.json
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.136.json
```
# 测试报告 v1.137

## Runbook V1137（90 步）

- `runbook-fg-validation-chain-duration-tier-registration-ledger-v1.137.json`
- C87–C88

## R19

- `probe-fg-de-so1003-delivery-commit-execute.py`
- 集成数据 SC-012：`can_commit=true`，与契约样例 tests 区分

## 本地验证

```bash
python3 scripts/validate-fg-de-integrated-so1003-delivery-commit-execute-probe.py docs/development/fixtures/fg-de-integrated-so1003-delivery-commit-execute-probe-v1.137.json
python3 scripts/validate-runbook-fg-validation-chain-duration-tier-rehearsal-gate.py docs/development/fixtures/runbook-fg-validation-chain-duration-tier-rehearsal-gate-v1.137.json
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.137.json
```
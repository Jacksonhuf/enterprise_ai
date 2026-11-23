# 测试报告 v1.135

## Runbook

- `runbook-r21-v1134-dashboard-ci-dedup-audit-ledger-v1.135.json`
- `runbook-r21-v1134-dashboard-ci-dedup-rehearsal-gate-v1.135.json`
- 链 **V1135**（84 步）；**C83–C84**

## R19

- `fg-de-integrated-so1003-smoke-probe-v1.135.json`
- `scripts/probe-fg-de-so1003-replenishment-boundary.py`

## 本地验证

```bash
python3 scripts/validate-fg-de-integrated-so1003-smoke-probe.py docs/development/fixtures/fg-de-integrated-so1003-smoke-probe-v1.135.json
python3 scripts/validate-runbook-r21-v1134-dashboard-ci-dedup-audit-ledger.py docs/development/fixtures/runbook-r21-v1134-dashboard-ci-dedup-audit-ledger-v1.135.json
python3 scripts/validate-runbook-first-fill-rehearsal-table.py docs/development/fixtures/schema8-runbook-first-fill-rehearsal-table-v1.135.json
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.135.json
```
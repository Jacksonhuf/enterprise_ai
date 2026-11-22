# 测试报告 v1.81

## 增量

- `runbook-r21-slo-signoff-pending-team-adoption-recheck-ledger-v1.81.json`（pending 签收与 v1.80 采纳 shape 同窗复检）
- `runbook-r21-slo-signoff-pending-team-adoption-rehearsal-gate-v1.81.json`（复检 + v1.80 采纳门禁同窗）
- 链 **V181**（71 步）；**C71–C72**

## 本地验证

```bash
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.81.json
python3 scripts/validate-runbook-r21-slo-signoff-pending-team-adoption-recheck-ledger.py docs/development/fixtures/runbook-r21-slo-signoff-pending-team-adoption-recheck-ledger-v1.81.json
python3 scripts/validate-runbook-r21-slo-signoff-pending-team-adoption-rehearsal-gate.py docs/development/fixtures/runbook-r21-slo-signoff-pending-team-adoption-rehearsal-gate-v1.81.json
python3 scripts/validate-runbook-rehearsal-chain-orchestration.py docs/development/fixtures/runbook-rehearsal-chain-orchestration-v1.81.json
python3 scripts/validate-r21-open-gap-dashboard-linkage.py docs/development/fixtures/r21-open-gap-dashboard-linkage-v1.81.json
```
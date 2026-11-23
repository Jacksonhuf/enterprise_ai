# 测试报告 v1.130

## 增量

- `runbook-r22-uat-slo-formal-pending-triple-registration-ledger-v1.130.json`（UAT/SLO 交叉引用、正式 SLO、pending 复检三向登记）
- `runbook-r22-uat-slo-formal-pending-triple-rehearsal-gate-v1.130.json`（三向登记与 v1.81 pending/采纳门禁同窗）
- 链 **V1130**（73 步）；**C73–C74**

## 本地验证

```bash
python3 scripts/validate-runbook-log-rehearsal-alignment.py docs/development/fixtures/runbook-log-rehearsal-alignment-v1.130.json
python3 scripts/validate-runbook-r22-uat-slo-formal-pending-triple-registration-ledger.py docs/development/fixtures/runbook-r22-uat-slo-formal-pending-triple-registration-ledger-v1.130.json
python3 scripts/validate-runbook-r22-uat-slo-formal-pending-triple-rehearsal-gate.py docs/development/fixtures/runbook-r22-uat-slo-formal-pending-triple-rehearsal-gate-v1.130.json
python3 scripts/validate-runbook-rehearsal-chain-orchestration.py docs/development/fixtures/runbook-rehearsal-chain-orchestration-v1.130.json
FG_SKIP_REHEARSAL_CHAIN_ORCHESTRATION=1 python3 scripts/validate-r21-open-gap-dashboard-linkage.py docs/development/fixtures/r21-open-gap-dashboard-linkage-v1.130.json
```